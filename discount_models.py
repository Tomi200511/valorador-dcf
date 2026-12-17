"""
discount_models.py
------------------
Cálculo comparativo del coste del capital propio (Ke) y WACC bajo tres enfoques:
1. CAPM (regresión OLS de retornos excedentes).
2. APT (regresión OLS múltiple contra sorpresas macroeconómicas de FRED).
3. Fama-French 5 Factores (proxy multifactorial vía Kenneth French Data Library).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import statsmodels.api as sm

from data_loader import MarketBundle

FF5_COLS = ["Mkt-RF", "SMB", "HML", "RMW", "CMA"]

APT_LABELS = {
    "CPI_Surprise": "Sorpresa Inflación (Δ CPI)",
    "Term_Spread_Chg": "Curva de Tipos (Δ 10Y-2Y)",
    "INDPRO_Growth": "Producción Industrial (INDPRO)",
    "Credit_Spread_Chg": "Spread Crédito (Δ BAA-10Y)",
    "Mkt-RF": "Exceso Mercado (Mkt-RF)",
}

FF5_LABELS = {
    "Mkt-RF": "Mercado (Mkt-RF)",
    "SMB": "Tamaño (SMB)",
    "HML": "Valor (HML)",
    "RMW": "Rentabilidad (RMW)",
    "CMA": "Inversión (CMA)",
}


@dataclass
class RegressionSummary:
    """Resultados estadísticos y financieros de un modelo de descuento."""

    model_name: str
    available: bool
    error_message: Optional[str] = None
    n_obs: int = 0
    r_squared: float = 0.0
    adj_r_squared: float = 0.0
    f_stat: float = 0.0
    f_pvalue: float = 1.0
    alpha_monthly: float = 0.0
    alpha_annual: float = 0.0
    alpha_pvalue: float = 1.0
    coeffs_table: pd.DataFrame = field(default_factory=pd.DataFrame)
    ke: float = 0.0
    wacc: float = 0.0
    weight_e: float = 1.0
    weight_d: float = 0.0
    after_tax_kd: float = 0.0
    ols_data: Optional[pd.DataFrame] = None
    warnings: List[str] = field(default_factory=list)


def calculate_wacc(
    ke: float,
    kd: float,
    tax_rate: float,
    equity_value: float,
    total_debt: float,
) -> Tuple[float, float, float, float]:
    """
    Calcula WACC = (E / (E + D)) * Ke + (D / (E + D)) * Kd * (1 - T).
    Devuelve (wacc, weight_e, weight_d, after_tax_kd).
    """
    e = max(0.0, float(equity_value))
    d = max(0.0, float(total_debt))
    total_cap = e + d
    if total_cap <= 0:
        return float(ke), 1.0, 0.0, float(kd * (1.0 - tax_rate))

    w_e = e / total_cap
    w_d = d / total_cap
    after_tax_kd = float(kd) * (1.0 - float(tax_rate))
    wacc = w_e * float(ke) + w_d * after_tax_kd
    return float(wacc), float(w_e), float(w_d), float(after_tax_kd)


def _get_historical_monthly_rf(
    bundle: MarketBundle,
    target_index: pd.PeriodIndex,
    fallback_rf_annual: float,
) -> pd.Series:
    """
    Construye la serie histórica mensual de Rf alineada a target_index.
    Prioridad: RF de Fama-French (T-Bill 1M exacto) -> GS10/12 -> Rf constante.
    """
    if not bundle.ff5_factors.empty and "RF" in bundle.ff5_factors.columns:
        rf_s = bundle.ff5_factors["RF"].reindex(target_index)
        if rf_s.notna().sum() >= max(6, int(0.8 * len(target_index))):
            return rf_s.ffill().bfill()

    if bundle.fred_gs10 is not None and not bundle.fred_gs10.empty:
        gs10_m = ((1.0 + bundle.fred_gs10) ** (1.0 / 12.0) - 1.0).reindex(target_index)
        if gs10_m.notna().sum() >= max(6, int(0.8 * len(target_index))):
            return gs10_m.ffill().bfill()

    const_m = (1.0 + fallback_rf_annual) ** (1.0 / 12.0) - 1.0
    return pd.Series(const_m, index=target_index, dtype=float)


def _safe_float(val: object, default: float = 0.0) -> float:
    """Convierte estadísticos de statsmodels (que pueden ser None/NaN) a float seguro."""
    try:
        f = float(val)  # type: ignore[arg-type]
        return f if np.isfinite(f) else default
    except Exception:
        return default


def estimate_historical_erp(bundle: MarketBundle, rf_annual: float) -> float:
    """Estima la Prima de Riesgo de Mercado anualizada histórica (Rm - Rf)."""
    if bundle.stock_returns.empty or bundle.market_returns.empty:
        return 0.05
    rf_m = _get_historical_monthly_rf(bundle, bundle.market_returns.index, rf_annual)
    df = pd.concat([bundle.market_returns.rename("rm"), rf_m.rename("rf")], axis=1).dropna()
    if df.empty:
        return 0.05
    # Anualización aritmética estándar en modelos lineales de primas
    return float((df["rm"] - df["rf"]).mean() * 12.0)


def estimate_ff5_historical_premia(
    ff5_factors: pd.DataFrame,
    window_years: Optional[int] = None,
) -> Dict[str, float]:
    """
    Calcula las primas históricas anualizadas (media mensual * 12) para cada factor FF5.
    Si window_years es None, utiliza toda la serie descargada (horizonte largo más estable).
    """
    defaults = {"Mkt-RF": 0.055, "SMB": 0.020, "HML": 0.025, "RMW": 0.030, "CMA": 0.020}
    if ff5_factors is None or ff5_factors.empty:
        return defaults

    sub = ff5_factors.copy()
    if window_years is not None and window_years > 0:
        sub = sub.tail(int(window_years * 12))

    out: Dict[str, float] = {}
    for col in FF5_COLS:
        if col in sub.columns and sub[col].notna().any():
            out[col] = float(sub[col].mean() * 12.0)
        else:
            out[col] = defaults[col]
    return out


def run_capm(
    bundle: MarketBundle,
    rf_annual: float,
    erp: float,
    kd: float,
    tax_rate: float,
    equity_value: float,
    total_debt: float,
) -> RegressionSummary:
    """
    Modelo CAPM:
    Regresión OLS: (Ri - Rf) = alpha + beta * (Rm - Rf) + epsilon
    Coste capital propio: Ke = Rf + beta * ERP
    """
    if bundle.stock_returns.empty or bundle.market_returns.empty:
        return RegressionSummary(
            model_name="CAPM",
            available=False,
            error_message="No hay suficientes retornos mensuales de la acción o del S&P 500.",
        )

    idx = bundle.stock_returns.index.intersection(bundle.market_returns.index)
    rf_m = _get_historical_monthly_rf(bundle, idx, rf_annual)
    df = pd.concat(
        [
            bundle.stock_returns.rename("ri"),
            bundle.market_returns.rename("rm"),
            rf_m.rename("rf"),
        ],
        axis=1,
    ).dropna()

    if len(df) < 12:
        return RegressionSummary(
            model_name="CAPM",
            available=False,
            error_message=f"Observaciones insuficientes para CAPM ({len(df)} meses; mínimo 12).",
        )

    warnings: List[str] = []
    if len(df) < 36:
        warnings.append(f"Muestra corta para Beta CAPM ({len(df)} meses). Se recomienda >= 36-60 meses.")

    df["ri_excess"] = df["ri"] - df["rf"]
    df["rm_excess"] = df["rm"] - df["rf"]

    y = df["ri_excess"]
    X = sm.add_constant(df[["rm_excess"]], has_constant="add")
    ols = sm.OLS(y, X).fit()

    beta = float(ols.params["rm_excess"])
    se = float(ols.bse["rm_excess"])
    tval = _safe_float(ols.tvalues["rm_excess"], 0.0)
    pval = _safe_float(ols.pvalues["rm_excess"], 1.0)

    alpha_m = float(ols.params["const"])
    alpha_a = (1.0 + alpha_m) ** 12 - 1.0
    alpha_p = _safe_float(ols.pvalues["const"], 1.0)

    contrib_ke = beta * float(erp)
    ke = float(rf_annual) + contrib_ke
    wacc, w_e, w_d, kd_net = calculate_wacc(ke, kd, tax_rate, equity_value, total_debt)

    if ke <= 0.01:
        warnings.append(f"Ke CAPM inusualmente bajo ({ke:.2%}). Revisa la Beta ({beta:.2f}) o la ERP.")

    coeffs = pd.DataFrame(
        [
            {
                "Factor": "Mercado (Rm - Rf)",
                "Beta": beta,
                "Beta_Raw": beta,
                "Std_Err": se,
                "t_Stat": tval,
                "p_Value": pval,
                "Prima_Anual": float(erp),
                "Contribucion_Ke": contrib_ke,
            }
        ]
    )

    return RegressionSummary(
        model_name="CAPM",
        available=True,
        n_obs=int(ols.nobs),
        r_squared=_safe_float(ols.rsquared, 0.0),
        adj_r_squared=_safe_float(ols.rsquared_adj, 0.0),
        f_stat=_safe_float(ols.fvalue, 0.0),
        f_pvalue=_safe_float(ols.f_pvalue, 1.0),
        alpha_monthly=alpha_m,
        alpha_annual=alpha_a,
        alpha_pvalue=alpha_p,
        coeffs_table=coeffs,
        ke=ke,
        wacc=wacc,
        weight_e=w_e,
        weight_d=w_d,
        after_tax_kd=kd_net,
        ols_data=df[["rm_excess", "ri_excess"]].copy(),
        warnings=warnings,
    )


def run_apt(
    bundle: MarketBundle,
    rf_annual: float,
    macro_premia: Dict[str, float],
    kd: float,
    tax_rate: float,
    equity_value: float,
    total_debt: float,
    include_market: bool = False,
    erp_for_market: float = 0.05,
) -> RegressionSummary:
    """
    Modelo APT Macroeconómico:
    Regresión OLS múltiple de los retornos excedentes frente a sorpresas macro (FRED).

    Nota de escalado cuantitativo:
    Cada factor macro k se reescala como: F_norm_k = ((F_k - mu_k) / sigma_k) * sigma_mkt.
    Esta transformación lineal preserva exactamente R², R² ajustado, t-stats y p-values,
    y sitúa las Betas en una escala comparable a la Beta de mercado, permitiendo calibrar
    primas de riesgo anualizadas (lambda_k) en porcentajes intuitivos (-8% a +8%).
    """
    if bundle.stock_returns.empty or bundle.fred_macro.empty:
        return RegressionSummary(
            model_name="APT (Macro)",
            available=False,
            error_message="Faltan retornos de la acción o series macroeconómicas de FRED.",
        )

    macro_cols = [
        c for c in ["CPI_Surprise", "Term_Spread_Chg", "INDPRO_Growth", "Credit_Spread_Chg"]
        if c in bundle.fred_macro.columns
    ]
    if not macro_cols:
        return RegressionSummary(
            model_name="APT (Macro)",
            available=False,
            error_message="No hay variables macroeconómicas válidas en los datos descargados.",
        )

    idx = bundle.stock_returns.index.intersection(bundle.fred_macro.index)
    rf_m = _get_historical_monthly_rf(bundle, idx, rf_annual)

    parts = [bundle.stock_returns.rename("ri"), rf_m.rename("rf"), bundle.fred_macro[macro_cols]]
    if include_market and not bundle.market_returns.empty:
        parts.append(bundle.market_returns.rename("rm"))

    df = pd.concat(parts, axis=1).dropna()
    min_obs = len(macro_cols) + (1 if include_market else 0) + 8
    if len(df) < min_obs:
        return RegressionSummary(
            model_name="APT (Macro)",
            available=False,
            error_message=f"Observaciones insuficientes para APT ({len(df)} meses; mínimo {min_obs}).",
        )

    warnings: List[str] = []
    if len(df) < 42:
        warnings.append(f"Muestra reducida para regresión múltiple APT ({len(df)} meses).")

    # Desviación típica de referencia (mercado) para escalar las sorpresas macro
    if "rm" in df.columns:
        mkt_excess = df["rm"] - df["rf"]
        sigma_mkt = float(mkt_excess.std(ddof=1))
    elif not bundle.market_returns.empty:
        sigma_mkt = float(bundle.market_returns.reindex(df.index).dropna().std(ddof=1))
    else:
        sigma_mkt = 0.045

    if not np.isfinite(sigma_mkt) or sigma_mkt <= 0:
        sigma_mkt = 0.045

    y = df["ri"] - df["rf"]

    X_norm = pd.DataFrame(index=df.index)
    scale_ratios: Dict[str, float] = {}
    used_cols: List[str] = []

    for col in macro_cols:
        std_k = float(df[col].std(ddof=1))
        if std_k > 1e-12:
            # Equivalencia exacta: beta_raw = beta_norm * (sigma_mkt / std_k)
            X_norm[col] = ((df[col] - df[col].mean()) / std_k) * sigma_mkt
            scale_ratios[col] = sigma_mkt / std_k
            used_cols.append(col)
        else:
            warnings.append(f"El factor {col} no presentó varianza suficiente y fue excluido.")

    if include_market and "rm" in df.columns:
        X_norm["Mkt-RF"] = df["rm"] - df["rf"]
        scale_ratios["Mkt-RF"] = 1.0
        used_cols.append("Mkt-RF")

    if not used_cols:
        return RegressionSummary(
            model_name="APT (Macro)",
            available=False,
            error_message="Ningún factor macroeconómico tuvo varianza válida para ejecutar OLS.",
        )

    X = sm.add_constant(X_norm[used_cols], has_constant="add")
    ols = sm.OLS(y, X).fit()

    rows = []
    total_risk_premium = 0.0
    for col in used_cols:
        b_norm = float(ols.params[col])
        b_raw = b_norm * scale_ratios[col]
        se = float(ols.bse[col])
        tval = _safe_float(ols.tvalues[col], 0.0)
        pval = _safe_float(ols.pvalues[col], 1.0)
        prem = float(erp_for_market if col == "Mkt-RF" else macro_premia.get(col, 0.0))
        contrib = b_norm * prem
        total_risk_premium += contrib
        rows.append(
            {
                "Factor": APT_LABELS.get(col, col),
                "Beta": b_norm,
                "Beta_Raw": b_raw,
                "Std_Err": se,
                "t_Stat": tval,
                "p_Value": pval,
                "Prima_Anual": prem,
                "Contribucion_Ke": contrib,
            }
        )

    alpha_m = float(ols.params["const"])
    alpha_a = (1.0 + alpha_m) ** 12 - 1.0
    alpha_p = _safe_float(ols.pvalues["const"], 1.0)

    ke = float(rf_annual) + total_risk_premium
    wacc, w_e, w_d, kd_net = calculate_wacc(ke, kd, tax_rate, equity_value, total_debt)

    if ols.rsquared_adj < 0.15:
        warnings.append(
            f"El poder explicativo macroeconómico es bajo (R² ajustado = {ols.rsquared_adj:.1%}), "
            "habitual en regresiones macro puras de una sola acción; considera incluir Mkt-RF."
        )
    if ke <= 0.01 or ke >= 0.30:
        warnings.append(
            f"El Ke APT resultante ({ke:.2%}) es extremo. Ajusta las primas macroeconómicas (λ) en la barra lateral."
        )

    # Guardamos los factores crudos para graficar su matriz de correlaciones
    corr_data = df[macro_cols].rename(columns=APT_LABELS).copy()

    return RegressionSummary(
        model_name="APT (Macro)",
        available=True,
        n_obs=int(ols.nobs),
        r_squared=_safe_float(ols.rsquared, 0.0),
        adj_r_squared=_safe_float(ols.rsquared_adj, 0.0),
        f_stat=_safe_float(ols.fvalue, 0.0),
        f_pvalue=_safe_float(ols.f_pvalue, 1.0),
        alpha_monthly=alpha_m,
        alpha_annual=alpha_a,
        alpha_pvalue=alpha_p,
        coeffs_table=pd.DataFrame(rows),
        ke=ke,
        wacc=wacc,
        weight_e=w_e,
        weight_d=w_d,
        after_tax_kd=kd_net,
        ols_data=corr_data,
        warnings=warnings,
    )


def run_ff5(
    bundle: MarketBundle,
    rf_annual: float,
    factor_premia: Dict[str, float],
    kd: float,
    tax_rate: float,
    equity_value: float,
    total_debt: float,
) -> RegressionSummary:
    """
    Modelo Multifactorial Proxy (Fama-French 5 Factores):
    (Ri - RF) = alpha + b1*(Mkt-RF) + b2*SMB + b3*HML + b4*RMW + b5*CMA + epsilon
    Ke = Rf + sum(bi * lambda_i)
    """
    if bundle.stock_returns.empty or bundle.ff5_factors.empty:
        return RegressionSummary(
            model_name="Fama-French 5F",
            available=False,
            error_message="Faltan retornos mensuales de la acción o factores de Kenneth French.",
        )

    missing_cols = [c for c in FF5_COLS + ["RF"] if c not in bundle.ff5_factors.columns]
    if missing_cols:
        return RegressionSummary(
            model_name="Fama-French 5F",
            available=False,
            error_message=f"Faltan columnas en datos Fama-French: {missing_cols}",
        )

    df = pd.concat(
        [bundle.stock_returns.rename("ri"), bundle.ff5_factors[FF5_COLS + ["RF"]]],
        axis=1,
    ).dropna()

    if len(df) < 15:
        return RegressionSummary(
            model_name="Fama-French 5F",
            available=False,
            error_message=(
                f"Observaciones solapadas insuficientes para FF5 ({len(df)} meses; mínimo 15). "
                "Ten en cuenta que la librería de Kenneth French suele publicarse con ~1-2 meses de retraso."
            ),
        )

    warnings: List[str] = []
    if len(df) < 36:
        warnings.append(f"Muestra corta para Fama-French 5F ({len(df)} meses).")

    y = df["ri"] - df["RF"]
    X = sm.add_constant(df[FF5_COLS], has_constant="add")
    ols = sm.OLS(y, X).fit()

    rows = []
    total_risk_premium = 0.0
    for col in FF5_COLS:
        beta = float(ols.params[col])
        se = float(ols.bse[col])
        tval = _safe_float(ols.tvalues[col], 0.0)
        pval = _safe_float(ols.pvalues[col], 1.0)
        prem = float(factor_premia.get(col, 0.0))
        contrib = beta * prem
        total_risk_premium += contrib
        rows.append(
            {
                "Factor": FF5_LABELS[col],
                "Beta": beta,
                "Beta_Raw": beta,
                "Std_Err": se,
                "t_Stat": tval,
                "p_Value": pval,
                "Prima_Anual": prem,
                "Contribucion_Ke": contrib,
            }
        )

    alpha_m = float(ols.params["const"])
    alpha_a = (1.0 + alpha_m) ** 12 - 1.0
    alpha_p = _safe_float(ols.pvalues["const"], 1.0)

    ke = float(rf_annual) + total_risk_premium
    wacc, w_e, w_d, kd_net = calculate_wacc(ke, kd, tax_rate, equity_value, total_debt)

    if ke <= 0.01 or ke >= 0.30:
        warnings.append(
            f"El Ke Fama-French 5F ({ke:.2%}) cae fuera del rango habitual (1%-30%). "
            "Prueba a usar el histórico largo para las primas o editarlas manualmente."
        )

    return RegressionSummary(
        model_name="Fama-French 5F",
        available=True,
        n_obs=int(ols.nobs),
        r_squared=_safe_float(ols.rsquared, 0.0),
        adj_r_squared=_safe_float(ols.rsquared_adj, 0.0),
        f_stat=_safe_float(ols.fvalue, 0.0),
        f_pvalue=_safe_float(ols.f_pvalue, 1.0),
        alpha_monthly=alpha_m,
        alpha_annual=alpha_a,
        alpha_pvalue=alpha_p,
        coeffs_table=pd.DataFrame(rows),
        ke=ke,
        wacc=wacc,
        weight_e=w_e,
        weight_d=w_d,
        after_tax_kd=kd_net,
        ols_data=df[FF5_COLS].copy(),
        warnings=warnings,
    )
