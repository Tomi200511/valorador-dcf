"""
data_loader.py
--------------
Extracción de datos financieros de EDGAR, macroeconómicos (FRED) y factores
de Fama-French (Kenneth French Data Library) con manejo robusto de errores.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from pandas_datareader import data as pdr
from sec_client import edgar_company
from sec_fundamentals import extract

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


def fetch_risk_free_rate() -> Tuple[float, str, Optional[str]]:
    """Último GS10 publicado; conserva el fallback original en caso de fallo."""
    try:
        gs10=pdr.DataReader('GS10','fred',start=datetime.now()-timedelta(days=120))
        values=pd.to_numeric(gs10.iloc[:,0],errors='coerce').dropna()
        if len(values) and 0.0 < float(values.iloc[-1])/100 < 0.20:
            return float(values.iloc[-1])/100, 'Reserva Federal vía FRED (GS10)', None
    except Exception:
        pass
    return 0.0425,'Fallback manual (4.25%)','No se pudo obtener GS10 en FRED; se usa el supuesto del 4,25 %.'


def fetch_company_fundamentals(ticker: str) -> CompanyFundamentals:
    ticker=ticker.strip().upper()
    facts,sub=edgar_company(ticker)
    result=extract(facts,sub,ticker)
    warnings=list(result.warnings)
    warnings.append('SEC: balance y acciones de la última presentación compatible; FCF e impuestos de ejercicios anuales. Comprueba fechas y etiquetas en los documentos originales.')
    rf_rate,rf_source,rf_warn=fetch_risk_free_rate()
    if rf_warn:warnings.append(rf_warn)
    cash=result.cash.value if result.cash and result.cash.value>=0 else np.nan
    debt=result.debt.value if result.debt and result.debt.value>=0 else np.nan
    annual=result.annual[-1] if result.annual else None
    dilution=annual.diluted.value if annual and annual.diluted and annual.diluted.value>0 else np.nan
    interest=abs(annual.interest.value) if annual and annual.interest else np.nan
    if not np.isfinite(dilution): warnings.append('N/D: acciones diluidas del último ejercicio. Introduce un valor antes de valorar.')
    tax_rates=[a.tax.value/a.pretax.value for a in result.annual if a.tax and a.pretax and a.pretax.value>0 and 0<=a.tax.value/a.pretax.value<=0.5]
    tax=float(np.mean(tax_rates[-4:])) if tax_rates else 0.21
    if not tax_rates:warnings.append('N/D: tasa impositiva efectiva compatible; se propone 21 % como supuesto editable.')
    if debt==0: kd=0.0
    elif np.isfinite(debt) and debt>0 and np.isfinite(interest) and 0.005<=interest/debt<=0.25: kd=interest/debt
    else:
        kd=rf_rate+0.015
        warnings.append('Coste histórico de deuda no disponible o fuera de rango: se propone Rf + 150 pb, editable.')
    records=[{'Year':a.period,'OCF':a.operating_cash.value,'CapEx':abs(a.capex.value),'FCF':a.operating_cash.value-abs(a.capex.value)} for a in result.annual if a.operating_cash and a.capex]
    historical=pd.DataFrame(records,columns=['Year','OCF','CapEx','FCF'])
    latest=records[-1] if records and annual and records[-1]['Year']==annual.period else None
    fcf_base=float(latest['FCF']) if latest else np.nan
    cagr=None
    if latest and len(records)>1 and records[0]['FCF']>0 and fcf_base>0:
        cagr=float((fcf_base/records[0]['FCF'])**(1/(len(records)-1))-1)
    if latest is None: warnings.append('N/D: no hay flujo operativo y CapEx compatibles en el último anual; no se reutiliza un ejercicio anterior.')
    elif fcf_base<=0:warnings.append('El FCF anual es cero o negativo; revisa los supuestos del DCF.')
    return CompanyFundamentals(ticker,result.name,'USD','N/D',result.industry,0.0,np.nan,dilution,debt,cash,tax,
                               interest,kd,rf_rate,rf_source,historical,cagr,fcf_base,
                               result.market_shares.value if result.market_shares else None,
                               f'https://www.sec.gov/edgar/browse/?CIK={result.cik}',warnings)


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
