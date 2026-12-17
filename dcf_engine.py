"""
dcf_engine.py
-------------
Motor de valoración por Descuento de Flujos de Caja (DCF):
- Proyección de Free Cash Flow a 5 años.
- Valor Terminal (Perpetuidad Creciente de Gordon) con validación WACC > g.
- Cálculo de Equity Value, Valor Intrínseco por acción, Margen de Seguridad y Upside.
- Matriz de sensibilidad 2D (WACC vs g).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd


@dataclass
class DCFResult:
    """Resultado completo de la valoración DCF bajo un modelo de descuento específico."""

    model_name: str
    valid: bool
    error_message: Optional[str] = None
    ke: float = 0.0
    wacc: float = 0.0
    terminal_growth: float = 0.0
    projections: pd.DataFrame = field(default_factory=pd.DataFrame)
    sum_pv_fcf: float = 0.0
    terminal_value: float = 0.0
    pv_terminal_value: float = 0.0
    tv_pct_of_ev: float = 0.0
    enterprise_value: float = 0.0
    cash: float = 0.0
    total_debt: float = 0.0
    equity_value: float = 0.0
    diluted_shares: float = 1.0
    intrinsic_value: float = 0.0
    current_price: float = 0.0
    upside_pct: Optional[float] = None
    margin_of_safety_pct: Optional[float] = None
    warnings: List[str] = field(default_factory=list)


def compute_dcf(
    model_name: str,
    fcf_base: float,
    growth_rates: List[float],
    ke: float,
    wacc: float,
    terminal_growth: float,
    cash: float,
    total_debt: float,
    diluted_shares: float,
    current_price: float,
) -> DCFResult:
    """
    Ejecuta el DCF a 5 años:
        FCF_t = FCF_{t-1} * (1 + g_t)
        PV(FCF) = sum_{t=1}^{5} FCF_t / (1 + WACC)^t
        TV_5 = FCF_5 * (1 + g) / (WACC - g)
        EV = PV(FCF) + TV_5 / (1 + WACC)^5
        Equity Value = EV + Cash - Total Debt
        Valor Intrínseco / Acción = Equity Value / Acciones Diluidas
    """
    warnings: List[str] = []

    if len(growth_rates) != 5:
        return DCFResult(
            model_name=model_name,
            valid=False,
            error_message="Se requieren exactamente 5 tasas de crecimiento (años 1 a 5).",
            ke=ke,
            wacc=wacc,
            terminal_growth=terminal_growth,
        )

    if diluted_shares <= 0:
        return DCFResult(
            model_name=model_name,
            valid=False,
            error_message="El número de acciones diluidas debe ser mayor que 0.",
            ke=ke,
            wacc=wacc,
            terminal_growth=terminal_growth,
        )

    if not np.isfinite(wacc) or wacc <= terminal_growth:
        return DCFResult(
            model_name=model_name,
            valid=False,
            error_message=(
                f"Condición de Gordon violada: WACC ({wacc:.2%}) debe ser estrictamente mayor "
                f"que la tasa perpetua g ({terminal_growth:.2%})."
            ),
            ke=ke,
            wacc=wacc,
            terminal_growth=terminal_growth,
            current_price=current_price,
        )

    if wacc - terminal_growth < 0.005:
        warnings.append(
            f"El diferencial WACC - g ({wacc - terminal_growth:.2%}) es muy estrecho (< 50 pb), "
            "lo que dispara la sensibilidad del Valor Terminal."
        )

    # Proyección y descuento de los 5 flujos explícitos
    proj_rows = []
    fcf_prev = float(fcf_base)
    sum_pv_fcf = 0.0
    for t_yr, g_t in enumerate(growth_rates, start=1):
        fcf_t = fcf_prev * (1.0 + float(g_t))
        disc_factor = 1.0 / ((1.0 + wacc) ** t_yr)
        pv_t = fcf_t * disc_factor
        sum_pv_fcf += pv_t
        proj_rows.append(
            {
                "Año": f"Año {t_yr}",
                "Crecimiento": float(g_t),
                "FCF_Proyectado": fcf_t,
                "Factor_Descuento": disc_factor,
                "PV_FCF": pv_t,
            }
        )
        fcf_prev = fcf_t

    projections = pd.DataFrame(proj_rows)
    fcf_5 = float(fcf_prev)

    if fcf_base <= 0:
        warnings.append(
            "El FCF base es <= 0: proyectar con tasas porcentuales amplifica o mantiene flujos negativos. "
            "Sustitúyelo por un FCF normalizado positivo para una valoración consistente."
        )
    if fcf_5 <= 0:
        warnings.append(
            "El FCF del Año 5 es <= 0; el Valor Terminal por Perpetuidad de Gordon carece de sentido económico positivo."
        )

    # Valor Terminal (Gordon Growth) y Enterprise Value
    tv_5 = (fcf_5 * (1.0 + terminal_growth)) / (wacc - terminal_growth)
    pv_tv = tv_5 / ((1.0 + wacc) ** 5)
    ev = sum_pv_fcf + pv_tv
    tv_pct = (pv_tv / ev * 100.0) if ev > 0 else 0.0

    # Puente EV -> Equity Value -> Precio Intrínseco
    equity_value = ev + float(cash) - float(total_debt)
    raw_iv = equity_value / float(diluted_shares)

    if raw_iv < 0:
        warnings.append(
            f"El Equity Value resultante es negativo ({equity_value:,.0f}); el valor intrínseco "
            "por acción se acota a 0.00 (responsabilidad limitada)."
        )
        intrinsic_value = 0.0
    else:
        intrinsic_value = float(raw_iv)

    # Upside = (IV - P) / P   |   Margen de Seguridad = (IV - P) / IV
    upside_pct = ((intrinsic_value - current_price) / current_price * 100.0) if current_price > 0 else None
    margin_of_safety_pct = (
        ((intrinsic_value - current_price) / intrinsic_value * 100.0)
        if intrinsic_value > 0
        else None
    )

    return DCFResult(
        model_name=model_name,
        valid=True,
        ke=float(ke),
        wacc=float(wacc),
        terminal_growth=float(terminal_growth),
        projections=projections,
        sum_pv_fcf=float(sum_pv_fcf),
        terminal_value=float(tv_5),
        pv_terminal_value=float(pv_tv),
        tv_pct_of_ev=float(tv_pct),
        enterprise_value=float(ev),
        cash=float(cash),
        total_debt=float(total_debt),
        equity_value=float(equity_value),
        diluted_shares=float(diluted_shares),
        intrinsic_value=intrinsic_value,
        current_price=float(current_price),
        upside_pct=upside_pct,
        margin_of_safety_pct=margin_of_safety_pct,
        warnings=warnings,
    )


def build_sensitivity_matrix(
    fcf_base: float,
    growth_rates: List[float],
    base_wacc: float,
    base_g: float,
    cash: float,
    total_debt: float,
    diluted_shares: float,
    current_price: float,
    wacc_step: float = 0.005,
    g_step: float = 0.005,
    n_steps: int = 3,
) -> pd.DataFrame:
    """
    Construye una matriz 2D (filas: WACC, columnas: g) con el valor intrínseco por acción.
    Las combinaciones inválidas (WACC <= g o WACC <= 0) se devuelven como NaN.
    """
    wacc_grid = [round(base_wacc + i * wacc_step, 6) for i in range(-n_steps, n_steps + 1)]
    g_grid = [round(base_g + j * g_step, 6) for j in range(-n_steps, n_steps + 1)]

    matrix = pd.DataFrame(
        index=[f"{w:.2%}" for w in wacc_grid],
        columns=[f"{g:.2%}" for g in g_grid],
        dtype=float,
    )

    for w in wacc_grid:
        for g in g_grid:
            if w <= g or w <= 0.001:
                matrix.loc[f"{w:.2%}", f"{g:.2%}"] = np.nan
            else:
                res = compute_dcf(
                    model_name="sens",
                    fcf_base=fcf_base,
                    growth_rates=growth_rates,
                    ke=w,
                    wacc=w,
                    terminal_growth=g,
                    cash=cash,
                    total_debt=total_debt,
                    diluted_shares=diluted_shares,
                    current_price=current_price,
                )
                matrix.loc[f"{w:.2%}", f"{g:.2%}"] = res.intrinsic_value if res.valid else np.nan

    matrix.index.name = "WACC \\ g"
    return matrix


def _fmt_scale(val: float) -> str:
    """Formatea magnitudes en B (miles de millones) o M (millones) según escala."""
    if abs(val) >= 1e9:
        return f"{val / 1e9:,.2f}B"
    return f"{val / 1e6:,.2f}M"


def build_comparison_table(results: List[DCFResult]) -> pd.DataFrame:
    """Consolida los resultados de CAPM, APT y FF5 en una tabla ejecutiva."""
    rows = []
    for r in results:
        if not r.valid:
            rows.append(
                {
                    "Modelo": r.model_name,
                    "Ke": f"{r.ke:.2%}" if np.isfinite(r.ke) else "N/D",
                    "WACC": f"{r.wacc:.2%}" if np.isfinite(r.wacc) else "N/D",
                    "PV(FCF)": "N/A",
                    "PV(TV)": "N/A",
                    "% TV / EV": "N/A",
                    "Enterprise Value": "N/A",
                    "Equity Value": "N/A",
                    "Valor Intrínseco": "N/A (WACC <= g)",
                    "Margen Seg. (%)": "N/A",
                    "Upside (%)": "N/A",
                }
            )
        else:
            rows.append(
                {
                    "Modelo": r.model_name,
                    "Ke": f"{r.ke:.2%}",
                    "WACC": f"{r.wacc:.2%}",
                    "PV(FCF)": _fmt_scale(r.sum_pv_fcf),
                    "PV(TV)": _fmt_scale(r.pv_terminal_value),
                    "% TV / EV": f"{r.tv_pct_of_ev:.1f}%",
                    "Enterprise Value": _fmt_scale(r.enterprise_value),
                    "Equity Value": _fmt_scale(r.equity_value),
                    "Valor Intrínseco": f"{r.intrinsic_value:,.2f}",
                    "Margen Seg. (%)": f"{r.margin_of_safety_pct:+.1f}%" if r.margin_of_safety_pct is not None else "N/D",
                    "Upside (%)": f"{r.upside_pct:+.1f}%" if r.upside_pct is not None else "N/D",
                }
            )
    return pd.DataFrame(rows)
