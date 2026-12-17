"""
data_loader.py
--------------
Extracción y limpieza de datos financieros, macroeconómicos (FRED) y factores
de Fama-French (Kenneth French Data Library) con manejo robusto de errores.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf
from pandas_datareader import data as pdr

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
    raw_beta_yf: Optional[float] = None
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


def _extract_close_series(df: pd.DataFrame) -> pd.Series:
    """Extrae una Serie de cierres ajustados compatible con MultiIndex de yfinance."""
    if df is None or df.empty:
        return pd.Series(dtype=float)

    if isinstance(df.columns, pd.MultiIndex):
        level0 = df.columns.get_level_values(0)
        if "Adj Close" in level0:
            sub = df["Adj Close"]
        elif "Close" in level0:
            sub = df["Close"]
        else:
            sub = df.iloc[:, 0]
        series = sub.iloc[:, 0] if isinstance(sub, pd.DataFrame) else sub
    else:
        if "Adj Close" in df.columns:
            series = df["Adj Close"]
        elif "Close" in df.columns:
            series = df["Close"]
        else:
            series = df.iloc[:, 0]

    series = pd.to_numeric(series, errors="coerce").dropna()
    return series


def _to_monthly_period_index(obj: pd.Series | pd.DataFrame) -> pd.Series | pd.DataFrame:
    """
    Convierte un índice datetime o period a PeriodIndex('M') único,
    conservando la última observación del mes para evitar duplicados de yfinance.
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


def _find_row(df: pd.DataFrame, candidates: List[str]) -> Optional[pd.Series]:
    """Busca una fila de un estado financiero de yfinance de forma insensible a mayúsculas."""
    if df is None or df.empty:
        return None
    normalized = {str(idx).strip().lower(): idx for idx in df.index}
    for cand in candidates:
        key = cand.strip().lower()
        if key in normalized:
            raw = df.loc[normalized[key]]
            if isinstance(raw, pd.DataFrame):
                raw = raw.iloc[0]
            row = pd.to_numeric(raw, errors="coerce")
            return row.sort_index()  # Orden cronológico ascendente
    return None


def _latest_valid(series: Optional[pd.Series]) -> Optional[float]:
    """Devuelve el valor finito más reciente de una serie."""
    if series is None or series.empty:
        return None
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return None
    return float(clean.iloc[-1])


def fetch_risk_free_rate() -> Tuple[float, str, Optional[str]]:
    """
    Obtiene la tasa libre de riesgo (bono del Tesoro EE. UU. a 10 años):
    1) ^TNX en Yahoo Finance (cotizado en puntos porcentuales, p.ej. 4.25 -> 0.0425)
    2) GS10 en FRED
    3) Fallback conservador del 4.25%
    """
    try:
        tnx = yf.download("^TNX", period="1mo", interval="1d", progress=False, auto_adjust=False)
        close = _extract_close_series(tnx)
        if not close.empty:
            val = float(close.iloc[-1]) / 100.0
            if 0.0 < val < 0.20:
                return val, "Yahoo Finance (^TNX)", None
    except Exception:
        pass

    try:
        start = datetime.now() - timedelta(days=120)
        gs10 = pdr.DataReader("GS10", "fred", start=start)
        if not gs10.empty:
            val = float(gs10.iloc[-1, 0]) / 100.0
            if 0.0 < val < 0.20:
                return val, "FRED (GS10)", None
    except Exception:
        pass

    warn = "No se pudo obtener ^TNX ni FRED GS10 en vivo; se aplica Rf por defecto del 4.25%."
    return 0.0425, "Fallback manual (4.25%)", warn


def fetch_company_fundamentals(ticker: str) -> CompanyFundamentals:
    """Extrae precio, capitalización, deuda, caja, tasa fiscal, Kd e histórico de FCF."""
    ticker = ticker.strip().upper()
    if not ticker:
        raise ValueError("Debes introducir un ticker válido (ej. AAPL, MSFT, NVDA).")

    warnings: List[str] = []
    t = yf.Ticker(ticker)

    try:
        info = t.info or {}
    except Exception as exc:
        info = {}
        warnings.append(f"No se pudo leer ticker.info completo: {exc}")

    # Estados financieros (anuales)
    try:
        cashflow = t.cashflow
    except Exception:
        cashflow = pd.DataFrame()
    try:
        income_stmt = t.income_stmt
    except Exception:
        income_stmt = pd.DataFrame()
    try:
        balance_sheet = t.balance_sheet
    except Exception:
        balance_sheet = pd.DataFrame()

    # Tasa libre de riesgo actual
    rf_rate, rf_source, rf_warn = fetch_risk_free_rate()
    if rf_warn:
        warnings.append(rf_warn)

    # Metadatos
    name = info.get("longName") or info.get("shortName") or ticker
    currency = info.get("currency") or "USD"
    sector = info.get("sector") or "N/D"
    industry = info.get("industry") or "N/D"
    raw_beta_yf = info.get("beta")

    if currency != "USD":
        warnings.append(
            f"La acción cotiza en {currency}. Los factores de Fama-French, FRED y ^TNX están en USD; "
            "interpreta los resultados con cautela por posible desajuste de divisa y tipos."
        )

    # Precio actual
    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")
    if price is None or not np.isfinite(price) or price <= 0:
        hist_px = yf.download(ticker, period="1mo", interval="1d", progress=False, auto_adjust=False)
        px_series = _extract_close_series(hist_px)
        if not px_series.empty:
            price = float(px_series.iloc[-1])
        else:
            raise ValueError(f"No se encontraron datos de cotización para el ticker '{ticker}'.")
    current_price = float(price)

    # Acciones diluidas (prioridad: estado de resultados -> impliedShares -> sharesOutstanding)
    diluted_row = _find_row(income_stmt, ["Diluted Average Shares", "Basic Average Shares"])
    diluted_shares = _latest_valid(diluted_row)
    if diluted_shares is None or diluted_shares <= 0:
        diluted_shares = (
            info.get("impliedSharesOutstanding")
            or info.get("sharesOutstanding")
        )
        if diluted_shares is not None:
            warnings.append(
                "No se encontró 'Diluted Average Shares' en la cuenta de resultados; "
                "se utilizan acciones en circulación reportadas por Yahoo Finance."
            )

    market_cap = info.get("marketCap")
    if (diluted_shares is None or diluted_shares <= 0) and market_cap and current_price > 0:
        diluted_shares = float(market_cap) / current_price
        warnings.append("Acciones diluidas estimadas como Market Cap / Precio actual.")
    if diluted_shares is None or diluted_shares <= 0:
        diluted_shares = 1.0
        warnings.append("Faltan acciones diluidas; introduce el valor manualmente en la barra lateral.")
    diluted_shares = float(diluted_shares)

    if market_cap is None or not np.isfinite(market_cap) or market_cap <= 0:
        market_cap = current_price * diluted_shares
    market_cap = float(market_cap)

    # Deuda total financiera (D)
    debt_row = _find_row(balance_sheet, ["Total Debt"])
    total_debt = _latest_valid(debt_row)
    if total_debt is None:
        lt_debt = _latest_valid(
            _find_row(balance_sheet, ["Long Term Debt", "Long Term Debt And Capital Lease Obligation"])
        ) or 0.0
        st_debt = _latest_valid(
            _find_row(balance_sheet, ["Current Debt", "Current Debt And Capital Lease Obligation"])
        ) or 0.0
        if lt_debt > 0 or st_debt > 0:
            total_debt = lt_debt + st_debt
        else:
            total_debt = float(info.get("totalDebt") or 0.0)
    total_debt = max(0.0, float(total_debt))

    # Caja y equivalentes (Cash)
    cash_row = _find_row(
        balance_sheet,
        [
            "Cash Cash Equivalents And Short Term Investments",
            "Cash And Cash Equivalents",
            "Cash And Short Term Investments",
        ],
    )
    cash = _latest_valid(cash_row)
    if cash is None:
        cash = float(info.get("totalCash") or 0.0)
    cash = max(0.0, float(cash))

    # Tasa impositiva efectiva media (T) suavizada en los últimos ejercicios válidos
    tax_prov_row = _find_row(income_stmt, ["Tax Provision", "Income Tax Expense"])
    pretax_row = _find_row(income_stmt, ["Pretax Income", "Income Before Tax"])
    tax_rates: List[float] = []
    if tax_prov_row is not None and pretax_row is not None:
        tax_df = pd.concat([tax_prov_row.rename("tax"), pretax_row.rename("ebt")], axis=1).dropna()
        for _, r in tax_df.iterrows():
            if r["ebt"] > 0:
                eff = r["tax"] / r["ebt"]
                if 0.0 <= eff <= 0.50:
                    tax_rates.append(float(eff))

    if tax_rates:
        effective_tax_rate = float(np.mean(tax_rates[-4:]))
    else:
        effective_tax_rate = 0.21
        warnings.append(
            "No fue posible calcular una tasa impositiva efectiva estable (0%-50%); "
            "se aplica la tasa corporativa estándar de EE. UU. (21%)."
        )

    # Coste de la deuda estimado: Kd = Gastos Financieros / Deuda Total
    int_row = _find_row(
        income_stmt,
        ["Interest Expense", "Interest Expense Non Operating"],
    )
    raw_int = _latest_valid(int_row)
    interest_expense = abs(raw_int) if raw_int is not None else 0.0

    if total_debt <= 0:
        cost_of_debt_est = 0.0
        warnings.append("La compañía no reporta deuda financiera (D = 0); WACC será igual a Ke.")
    elif interest_expense > 0:
        kd_calc = interest_expense / total_debt
        if 0.005 <= kd_calc <= 0.25:
            cost_of_debt_est = float(kd_calc)
        else:
            cost_of_debt_est = rf_rate + 0.015
            warnings.append(
                f"El Kd implícito ({kd_calc:.2%}) cae fuera del rango típico (0.5%-25%). "
                f"Se aplica fallback Rf + 150 pb ({cost_of_debt_est:.2%}); puedes sobrescribirlo manualmente."
            )
    else:
        cost_of_debt_est = rf_rate + 0.015
        warnings.append(
            f"Sin gastos financieros explícitos; se estima Kd = Rf + 150 pb ({cost_of_debt_est:.2%}). "
            "Recomendable introducir la TIR real de los bonos si está disponible."
        )

    # Histórico de Free Cash Flow (FCF = OCF - CapEx)
    ocf_row = _find_row(
        cashflow,
        [
            "Operating Cash Flow",
            "Cash Flow From Continuing Operating Activities",
            "Total Cash From Operating Activities",
        ],
    )
    capex_row = _find_row(
        cashflow,
        [
            "Capital Expenditure",
            "Capital Expenditures",
            "Purchase Of PPE",
        ],
    )
    fcf_direct_row = _find_row(cashflow, ["Free Cash Flow"])

    fcf_records: List[Dict[str, float]] = []
    if ocf_row is not None and capex_row is not None:
        cf_df = pd.concat([ocf_row.rename("OCF"), capex_row.rename("CapEx")], axis=1).dropna()
        cf_df = cf_df.sort_index().tail(5)
        for dt, r in cf_df.iterrows():
            yr = str(pd.to_datetime(dt).year)
            ocf_val = float(r["OCF"])
            # yfinance suele reportar CapEx como flujo negativo; estandarizamos salida positiva
            capex_outflow = abs(float(r["CapEx"]))
            fcf_val = ocf_val - capex_outflow
            fcf_records.append({"Year": yr, "OCF": ocf_val, "CapEx": capex_outflow, "FCF": fcf_val})
    elif fcf_direct_row is not None:
        clean_fcf = fcf_direct_row.dropna().sort_index().tail(5)
        for dt, val in clean_fcf.items():
            yr = str(pd.to_datetime(dt).year)
            fcf_records.append({"Year": yr, "OCF": np.nan, "CapEx": np.nan, "FCF": float(val)})
        warnings.append("Faltaba OCF o CapEx desglosado; se utilizó la línea 'Free Cash Flow' reportada.")

    historical_fcf = pd.DataFrame(fcf_records)
    if historical_fcf.empty:
        fcf_base = 0.0
        historical_fcf_cagr = None
        warnings.append(
            "No se encontraron flujos de caja históricos. Introduce manualmente el FCF base en la barra lateral."
        )
    else:
        fcf_base = float(historical_fcf["FCF"].iloc[-1])
        first_fcf = float(historical_fcf["FCF"].iloc[0])
        n_years = len(historical_fcf) - 1
        if n_years >= 1 and first_fcf > 0 and fcf_base > 0:
            historical_fcf_cagr = float((fcf_base / first_fcf) ** (1.0 / n_years) - 1.0)
        else:
            historical_fcf_cagr = None
            warnings.append(
                "No se puede calcular la CAGR histórica del FCF porque el primer o último año es <= 0. "
                "Define manualmente el crecimiento proyectado."
            )
        if fcf_base <= 0:
            warnings.append(
                f"El FCF más reciente es negativo o cero ({fcf_base:,.0f} {currency}). "
                "El DCF clásico requiere FCF normalizado positivo; puedes ajustarlo manualmente."
            )

    return CompanyFundamentals(
        ticker=ticker,
        name=name,
        currency=currency,
        sector=sector,
        industry=industry,
        current_price=current_price,
        market_cap=market_cap,
        diluted_shares=diluted_shares,
        total_debt=total_debt,
        cash_and_equivalents=cash,
        effective_tax_rate=effective_tax_rate,
        interest_expense=interest_expense,
        cost_of_debt_est=cost_of_debt_est,
        rf_rate=rf_rate,
        rf_source=rf_source,
        historical_fcf=historical_fcf,
        historical_fcf_cagr=historical_fcf_cagr,
        fcf_base=fcf_base,
        raw_beta_yf=float(raw_beta_yf) if raw_beta_yf is not None and np.isfinite(raw_beta_yf) else None,
        warnings=warnings,
    )


def fetch_market_data(
    ticker: str,
    years: int = 5,
    ff_history_years: int = 20,
) -> MarketBundle:
    """
    Descarga retornos mensuales ajustados (acción y ^GSPC), variables macroeconómicas
    de FRED y factores Fama-French 5F de Kenneth French.
    """
    ticker = ticker.strip().upper()
    end_dt = datetime.now()
    # Margen extra para no perder observaciones iniciales tras pct_change()/diff()
    px_start = end_dt - timedelta(days=int(years * 365.25 + 120))
    fred_start = end_dt - timedelta(days=int(years * 365.25 + 540))
    ff_start = end_dt - timedelta(days=int(ff_history_years * 365.25))

    status: Dict[str, str] = {}
    warnings: List[str] = []

    # 1. Precios mensuales ajustados (acción y S&P 500)
    stock_returns = pd.Series(dtype=float)
    market_returns = pd.Series(dtype=float)
    stock_prices_norm = pd.DataFrame()
    try:
        px_stock = yf.download(ticker, start=px_start, end=end_dt, interval="1mo", auto_adjust=True, progress=False)
        px_mkt = yf.download("^GSPC", start=px_start, end=end_dt, interval="1mo", auto_adjust=True, progress=False)

        s_close = _to_monthly_period_index(_extract_close_series(px_stock))
        m_close = _to_monthly_period_index(_extract_close_series(px_mkt))

        if not s_close.empty and not m_close.empty:
            prices_df = pd.concat([s_close.rename(ticker), m_close.rename("S&P 500")], axis=1).dropna()
            # Conservar ventana de 5 años + 1 mes para calcular ~60 retornos
            prices_df = prices_df.tail(years * 12 + 1)
            rets = prices_df.pct_change(fill_method=None).dropna()
            stock_returns = rets[ticker].rename("stock_ret")
            market_returns = rets["S&P 500"].rename("mkt_ret")

            norm_df = (prices_df / prices_df.iloc[0]) * 100.0
            norm_df = norm_df.copy()
            norm_df.index = norm_df.index.to_timestamp()
            stock_prices_norm = norm_df
            status["Yahoo Finance"] = f"OK ({len(stock_returns)} meses alineados)"
        else:
            status["Yahoo Finance"] = "Sin datos suficientes"
            warnings.append(f"No se pudieron descargar precios mensuales para {ticker} y/o ^GSPC.")
    except Exception as exc:
        status["Yahoo Finance"] = f"Error: {exc}"
        warnings.append(f"Error al descargar precios mensuales en Yahoo Finance: {exc}")

    # 2. Variables macroeconómicas de FRED (para APT)
    fred_macro = pd.DataFrame()
    fred_gs10: Optional[pd.Series] = None
    try:
        raw_fred_cols: Dict[str, pd.Series] = {}
        for code, alias in FRED_MACRO_SERIES.items():
            df_f = pdr.DataReader(code, "fred", start=fred_start, end=end_dt)
            ser = pd.to_numeric(df_f.iloc[:, 0], errors="coerce").dropna()
            raw_fred_cols[alias] = _to_monthly_period_index(ser)

        # GS10 mensual como fuente histórica alternativa de Rf
        try:
            df_gs10 = pdr.DataReader("GS10", "fred", start=fred_start, end=end_dt)
            ser_gs10 = pd.to_numeric(df_gs10.iloc[:, 0], errors="coerce").dropna() / 100.0
            fred_gs10 = _to_monthly_period_index(ser_gs10).rename("GS10")
        except Exception:
            fred_gs10 = None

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
