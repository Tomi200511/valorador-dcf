"""
data_loader.py
--------------
Extracción de datos financieros de EDGAR, macroeconómicos (FRED) y factores
de Fama-French (Kenneth French Data Library) con manejo robusto de errores.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from pandas_datareader import data as pdr
from sec_client import edgar_company
from sec_fundamentals import Company, extract
from dcf_sec_period import DcfPeriod, IFRS, historical_cagr, select_dcf_period

VISITOR_MARKET_CURRENCY = "USD"

# Series macroeconómicas de FRED para el modelo APT
FRED_MACRO_SERIES = {
    "CPIAUCSL": "CPI",       # Índice de Precios al Consumo (EE. UU., mensual)
    "T10Y2Y": "T10Y2Y",      # Pendiente curva de tipos 10Y - 2Y (diaria, %)
    "INDPRO": "INDPRO",      # Índice de Producción Industrial (mensual)
    "BAA10Y": "BAA10Y",      # Spread de crédito Moody's Baa - 10Y Treasury (diaria, %)
}


@dataclass
class CompanyFundamentals:
    """Instantánea fundamental y financiera de la empresa objetivo."""

    ticker: str
    name: str
    currency: str
    sector: str
    industry: str
    current_price: float
    market_cap: float
    diluted_shares: float
    total_debt: float
    cash_and_equivalents: float
    effective_tax_rate: float
    interest_expense: float
    cost_of_debt_est: float
    rf_rate: float
    rf_source: str
    historical_fcf: pd.DataFrame
    historical_fcf_cagr: Optional[float]
    fcf_base: float
    market_shares: Optional[float] = None
    sec_source: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    sec_period: DcfPeriod | None = None
    market_shares_date: str | None = None
    market_shares_filed: str | None = None
    market_shares_url: str | None = None
    annual_average_shares_fy: str | None = None
    rf_observation_date: date | None = None
    reference_price_date: date | None = None
    reporting_currency: str | None = None


@dataclass
class MarketBundle:
    """Series temporales mensuales alineadas mediante PeriodIndex('M')."""

    stock_returns: pd.Series
    market_returns: pd.Series
    stock_prices_norm: pd.DataFrame
    fred_macro: pd.DataFrame
    fred_gs10: Optional[pd.Series]
    ff5_factors: pd.DataFrame
    status: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


def _to_monthly_period_index(obj: pd.Series | pd.DataFrame) -> pd.Series | pd.DataFrame:
    """
    Convierte un índice datetime o period a PeriodIndex('M') único,
    conservando la última observación del mes para evitar periodos duplicados.
    """
    if obj is None or obj.empty:
        return obj
    out = obj.copy()
    if isinstance(out.index, pd.PeriodIndex):
        out.index = out.index.asfreq("M")
    else:
        idx = pd.to_datetime(out.index)
        if getattr(idx, "tz", None) is not None:
            idx = idx.tz_localize(None)
        out.index = idx.to_period("M")
    out = out.groupby(level=0).last().sort_index()
    return out


def sec_today() -> date:
    return datetime.now(ZoneInfo('America/New_York')).date()


def fetch_risk_free_rate(*, as_of: date) -> tuple[float, str, Optional[str], date | None]:
    """Current public release only. Historical values need a certified vintage."""
    if as_of < sec_today():
        return .0425,'Supuesto editable (sin vintage FRED)', 'Corte histórico: no se usa un dato FRED actual para reconstruir Rf.',None
    try:
        gs10=pdr.DataReader('GS10','fred',start=datetime.now()-timedelta(days=120),end=pd.Timestamp(as_of))
        values=pd.to_numeric(gs10.iloc[:,0],errors='coerce').dropna().sort_index()
        values=values[[pd.Timestamp(x).date()<=as_of for x in values.index]]
        if len(values) and 0.0 < float(values.iloc[-1])/100 < 0.20:
            observed=pd.Timestamp(values.index[-1]).date()
            return float(values.iloc[-1])/100, 'Reserva Federal vía FRED (GS10)', None, observed
    except Exception:
        pass
    return .0425,'Supuesto editable (4,25 %)','No se pudo obtener GS10 en FRED; se usa el supuesto del 4,25 %.',None


def fetch_company_fundamentals(ticker: str, *, as_of: date | None = None) -> CompanyFundamentals:
    ticker=ticker.strip().upper()
    as_of=as_of or sec_today()
    if as_of>sec_today(): raise ValueError('La fecha de corte no puede estar en el futuro.')
    facts,sub=edgar_company(ticker)
    context=select_dcf_period(facts,sub,ticker,as_of=as_of)
    selected=context.selected
    if selected and selected.cfo_refs[0].taxonomy==IFRS:
        # The reviewed 20-F adapter verifies only the statement period and balance.
        # Do not borrow a US-GAAP average share count, interest, cash or tax for IFRS.
        if str(sub.get('sic',''))[:2] in {'60','61','62','63','64','65','67'}:
            raise ValueError('El DCF empresarial no cubre este sector financiero o inmobiliario con el mapeo actual.')
        result=Company(int(sub['cik']),sub.get('name') or facts.get('entityName') or ticker,
                       sub.get('sicDescription') or 'N/D',selected.currency,None,None,None,(),
                       ('20-F IFRS: periodo, caja y deuda cuando están disponibles. Conteo puntual, interés y tasa fiscal IFRS no automatizados.',))
    else:
        result=extract(facts,sub,ticker,as_of=as_of)
    reporting_ccy=selected.currency if selected else None
    # An explicit USD manual basis survives a missing SEC period, with no USD market comparison.
    model_ccy=reporting_ccy or VISITOR_MARKET_CURRENCY
    warnings=[w for w in result.warnings if not w.startswith(('N/D: la SEC no devolvió caja','N/D: la SEC no devolvió deuda'))]
    if context.code=='TTM_COMPARABLE_UNAVAILABLE':
        warnings.append('No hay YTD actual y anterior comparables para el cierre más reciente; se muestra el último FY coherente, no una estimación anualizada.')
    elif context.code=='TTM_BALANCE_UNAVAILABLE':
        warnings.append('El posible TTM no se usa: falta caja o deuda del mismo cierre. Se muestra el último FY coherente.')
    elif context.code=='FY_UNAVAILABLE':
        warnings.append('N/D: no hay flujo operativo y CapEx anuales comparables con documentación disponible a la fecha de corte.')
    if reporting_ccy==VISITOR_MARKET_CURRENCY:
        rf_rate,rf_source,rf_warn,rf_on=fetch_risk_free_rate(as_of=as_of)
        if rf_warn: warnings.append(rf_warn)
    else:
        rf_rate,rf_source,rf_on=0.0,'No aplicado: factores en USD',None
    cash=context.cash.value if context.cash and context.cash.unit==reporting_ccy else np.nan
    debt=context.debt.value if context.debt and context.debt.unit==reporting_ccy else np.nan
    if context.cash is None: warnings.append('N/D: caja del cierre contable seleccionado. Se puede introducir un supuesto manual fechado.')
    if context.debt is None: warnings.append('N/D: deuda del cierre contable seleccionado. Se puede introducir un supuesto manual fechado.')
    annual=result.annual[-1] if result.annual else None
    dilution=annual.diluted.value if annual and annual.diluted and annual.diluted.value>0 else np.nan
    interest=abs(annual.interest.value) if annual and annual.interest else np.nan
    tax_rates=[a.tax.value/a.pretax.value for a in result.annual if a.tax and a.pretax and a.pretax.value>0 and 0<=a.tax.value/a.pretax.value<=0.5]
    tax=float(np.mean(tax_rates[-4:])) if tax_rates else .21
    if not tax_rates: warnings.append('N/D: tasa impositiva efectiva compatible; se propone 21 % como supuesto editable.')
    if debt==0: kd=0.0
    elif (context.selected and annual and context.selected.end==annual.period and np.isfinite(debt) and debt>0
          and np.isfinite(interest) and .005<=interest/debt<=.25):
        kd=interest/debt
    else:
        kd=rf_rate+.015
        warnings.append('Coste histórico de deuda no disponible, no comparable por fecha o fuera de rango: se propone Rf + 150 pb, editable.')
    records=[]; points=[]
    for a in result.annual:
        o,c=a.operating_cash,a.capex
        if not o or not c or o.start!=c.start or c.value<0: continue
        entry={'Year':a.period,'OCF':o.value,'CapEx':c.value,'FCF':o.value-c.value}
        records.append(entry)
        points.append((o.start,a.period,(o.basis,c.basis),result.currency,entry['FCF']))
    historical=pd.DataFrame(records,columns=['Year','OCF','CapEx','FCF'])
    cagr=historical_cagr(points) if annual and points and points[-1][1]==annual.period else None
    if cagr is None and len(records)>1:
        warnings.append('N/D: CAGR histórico sin extremos positivos o sin periodos fiscales consecutivos y comparables.')
    fcf_base=selected.descriptive_cfo_less_capex if selected else np.nan
    if selected and fcf_base<=0: warnings.append('El CFO − CapEx descriptivo es cero o negativo; no se usa como flujo automático.')
    shares=result.market_shares
    return CompanyFundamentals(ticker,result.name,model_ccy,'N/D',result.industry,0.0,np.nan,dilution,debt,cash,tax,
                               interest,kd,rf_rate,rf_source,historical,cagr,fcf_base,
                               shares.value if shares else None, f'https://www.sec.gov/edgar/browse/?CIK={result.cik}',warnings,
                               sec_period=context, market_shares_date=shares.end if shares else None,
                               market_shares_filed=shares.filing.filed if shares else None,
                               market_shares_url=shares.filing.url if shares else None,
                               annual_average_shares_fy=annual.period if annual else None, rf_observation_date=rf_on,
                               reporting_currency=reporting_ccy)


@dataclass(frozen=True)
class ReferencePrice:
    price: float | None
    price_date: date | None
    market_cap: float | None
    cap_source: str | None
    issue: str | None = None


def align_reference_price(price, price_date, *, as_of:date, shares=None, shares_date=None, shares_filed=None,
                          manual_cap=None, reporting_currency=VISITOR_MARKET_CURRENCY)->ReferencePrice:
    """An optional comparison is independent of a valid intrinsic estimate."""
    if reporting_currency!=VISITOR_MARKET_CURRENCY:
        return ReferencePrice(None,None,None,None,'CURRENCY_UNVERIFIED_OR_MISMATCH')
    valid_price=price is not None and np.isfinite(price) and price>0 and isinstance(price_date,date) and price_date<=as_of
    issue=None if price is None or valid_price else 'PRICE_DATE_INVALID'
    if manual_cap is not None and np.isfinite(manual_cap) and manual_cap>0:
        return ReferencePrice(float(price) if valid_price else None,price_date if valid_price else None,float(manual_cap),'manual_at_cutoff',issue)
    cap=None
    if (valid_price and shares is not None and np.isfinite(shares) and shares>0 and shares_date and shares_filed
            and shares_date<=shares_filed<=price_date.isoformat()):
        candidate=float(price)*float(shares)
        if np.isfinite(candidate): cap=candidate
    return ReferencePrice(float(price) if valid_price else None,price_date if valid_price else None,cap,
                          'manual_price_times_last_sec_basic' if cap is not None else None,issue)


def fetch_market_data(
    ticker: str,
    years: int = 5,
    ff_history_years: int = 20,
    include_factors: bool = True,
) -> MarketBundle:
    """
    Solo carga factores macro y Fama-French. Los precios los puede aportar cada visitante.
    """
    ticker = ticker.strip().upper()
    end_dt = datetime.now()
    fred_start = end_dt - timedelta(days=int(years * 365.25 + 540))
    ff_start = end_dt - timedelta(days=int(ff_history_years * 365.25))

    status: Dict[str, str] = {}
    warnings: List[str] = []

    stock_returns = pd.Series(dtype=float)
    market_returns = pd.Series(dtype=float)
    stock_prices_norm = pd.DataFrame()
    status['Cotizaciones automáticas'] = 'No incluidas: precio manual o CSV propio'
    if not include_factors:
        return MarketBundle(stock_returns, market_returns, stock_prices_norm, pd.DataFrame(), None, pd.DataFrame(), status, warnings)

    # 2. Variables macroeconómicas de FRED (para APT)
    fred_macro = pd.DataFrame()
    fred_gs10: Optional[pd.Series] = None
    try:
        def read_series(code):
            df=pdr.DataReader(code,'fred',start=fred_start,end=end_dt,retry_count=1)
            return _to_monthly_period_index(pd.to_numeric(df.iloc[:,0],errors='coerce').dropna())
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs={code:pool.submit(read_series,code) for code in (*FRED_MACRO_SERIES,'GS10')}
            raw_fred_cols={alias:jobs[code].result() for code,alias in FRED_MACRO_SERIES.items()}
            try:
                fred_gs10=(jobs['GS10'].result()/100.0).rename('GS10')
            except Exception:
                fred_gs10=None

        macro_raw = pd.DataFrame(raw_fred_cols).sort_index()
        # Transformación a variaciones / sorpresas macroeconómicas (unidades decimales)
        macro_trans = pd.DataFrame(index=macro_raw.index)
        # Sorpresa inflacionaria: cambio en la tasa de inflación mensual
        macro_trans["CPI_Surprise"] = macro_raw["CPI"].pct_change(fill_method=None).diff()
        # Cambio en pendiente de la curva 10Y-2Y (bps -> decimal)
        macro_trans["Term_Spread_Chg"] = (macro_raw["T10Y2Y"] / 100.0).diff()
        # Crecimiento mensual de la Producción Industrial
        macro_trans["INDPRO_Growth"] = macro_raw["INDPRO"].pct_change(fill_method=None)
        # Cambio en diferencial de crédito corporativo Baa-10Y (bps -> decimal)
        macro_trans["Credit_Spread_Chg"] = (macro_raw["BAA10Y"] / 100.0).diff()

        fred_macro = macro_trans.dropna()
        status["FRED (Macro APT)"] = f"OK ({len(fred_macro)} meses disponibles)"
    except Exception as exc:
        status["FRED (Macro APT)"] = f"Error: {exc}"
        warnings.append(
            f"No se pudieron obtener series macro de FRED ({exc}). "
            "El modelo APT quedará temporalmente deshabilitado hasta recuperar conexión."
        )

    # 3. Factores Fama-French 5F (Kenneth French Data Library)
    ff5_factors = pd.DataFrame()
    try:
        ff_dict = pdr.DataReader("F-F_Research_Data_5_Factors_2x3", "famafrench", start=ff_start)
        ff_monthly = ff_dict[0].copy()
        ff_monthly.columns = [str(c).strip() for c in ff_monthly.columns]
        # Valores publicados en puntos porcentuales -> convertir a decimales
        ff_monthly = ff_monthly.apply(pd.to_numeric, errors="coerce") / 100.0
        ff_monthly = _to_monthly_period_index(ff_monthly)
        ff5_factors = ff_monthly.dropna().sort_index()
        status["Kenneth French (FF5)"] = (
            f"OK ({len(ff5_factors)} meses desde {ff5_factors.index.min()})"
        )
    except Exception as exc:
        status["Kenneth French (FF5)"] = f"Error: {exc}"
        warnings.append(
            f"No se pudo conectar a Kenneth French Data Library ({exc}). "
            "El modelo Fama-French 5F quedará temporalmente deshabilitado."
        )

    return MarketBundle(
        stock_returns=stock_returns,
        market_returns=market_returns,
        stock_prices_norm=stock_prices_norm,
        fred_macro=fred_macro,
        fred_gs10=fred_gs10,
        ff5_factors=ff5_factors,
        status=status,
        warnings=warnings,
    )
