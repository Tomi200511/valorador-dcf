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
from enum import StrEnum
from math import isfinite
from numbers import Real
from typing import List, Optional

import numpy as np
import pandas as pd


class FlowType(StrEnum):
    FCFF = 'FCFF'
    FCFE = 'FCFE'

    @property
    def rate_label(self) -> str:
        return 'WACC' if self is FlowType.FCFF else 'Ke'


def _finite(value: object) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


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
    tv_pct_of_ev: Optional[float] = None
    enterprise_value: Optional[float] = None
    cash: Optional[float] = None
    total_debt: Optional[float] = None
    equity_value: float = 0.0
    diluted_shares: float = 1.0
    intrinsic_value: Optional[float] = None
    current_price: float = 0.0
    upside_pct: Optional[float] = None
    margin_of_safety_pct: Optional[float] = None
    warnings: List[str] = field(default_factory=list)
    flow_type: FlowType = FlowType.FCFF
    discount_rate: Optional[float] = None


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
    *,
    flow_type: FlowType = FlowType.FCFF,
    explicit_flows: Optional[List[float]] = None,
) -> DCFResult:
    """Discount a named basis; FCFF uses WACC and an EV bridge, FCFE uses Ke directly."""
    mode = FlowType(flow_type)
    discount = wacc if mode is FlowType.FCFF else ke
    warnings = []

    def invalid(message, projections=None):
        return DCFResult(model_name, False, error_message=message, ke=ke, wacc=wacc,
                         flow_type=mode, discount_rate=discount if _finite(discount) else None,
                         terminal_growth=terminal_growth, current_price=current_price,
                         projections=projections if projections is not None else pd.DataFrame(), warnings=warnings)

    if not _finite(diluted_shares) or diluted_shares <= 0:
        return invalid('El número de acciones debe ser finito y mayor que cero.')
    if mode is FlowType.FCFF and not all(_finite(v) and v >= 0 for v in (cash, total_debt)):
        return invalid('El FCFF necesita caja y deuda financiera válidas para pasar de EV a patrimonio.')
    if not _finite(terminal_growth) or terminal_growth <= -1:
        return invalid('El crecimiento perpetuo debe ser finito y superior al −100 %.')
    if not _finite(discount) or discount <= 0 or discount <= terminal_growth:
        return invalid(f'La tasa {mode.rate_label} debe ser positiva y mayor que g para usar Gordon.')
    if discount - terminal_growth < .005:
        warnings.append(f'El diferencial {mode.rate_label} − g es inferior a 50 pb: el valor terminal es muy sensible.')
    if explicit_flows is not None:
        if len(explicit_flows) != 5 or not all(_finite(f) for f in explicit_flows):
            return invalid(f'Introduce cinco flujos anuales {mode.value} finitos.')
        flows = list(explicit_flows)
        growth = [None] + [flows[i]/flows[i-1]-1 if flows[i-1]>0 else None for i in range(1,5)]
    else:
        if len(growth_rates)!=5 or not all(_finite(g) and g>=-1 for g in growth_rates):
            return invalid('Se requieren cinco tasas de crecimiento anuales finitas, ninguna inferior a −100 %.')
        if not _finite(fcf_base):
            return invalid(f'Introduce una base {mode.value}; CFO − CapEx histórico no se copia automáticamente.')
        flows, growth, prev = [], growth_rates, fcf_base
        for g in growth:
            prev *= 1+g
            flows.append(prev)
        if fcf_base<=0:
            warnings.append('Una base negativa no se recupera por multiplicación. Introduce cinco flujos explícitos si puedes justificar la recuperación.')
    if not all(_finite(f) for f in flows):
        return invalid('La proyección excede el rango numérico admitido.')
    projections = pd.DataFrame([
        {'Año':f'Año {i}', 'Crecimiento':g, 'FCF_Proyectado':flow, 'Factor_Descuento':factor, 'PV_FCF':flow*factor}
        for i,(flow,g) in enumerate(zip(flows,growth),1) for factor in [(1/(1+discount))**i]
    ])
    next_flow = flows[-1]*(1+terminal_growth)
    if not _finite(next_flow) or next_flow<=0:
        return invalid(f'Gordon no es aplicable: el {mode.value} terminal debe ser positivo. Revisa los flujos de recuperación.',projections)
    pv_flows = float(projections['PV_FCF'].sum())
    terminal = next_flow/(discount-terminal_growth)
    pv_tv = terminal*(1/(1+discount))**5
    total = pv_flows+pv_tv
    equity = total+cash-total_debt if mode is FlowType.FCFF else total
    if not all(_finite(n) for n in (pv_flows,terminal,pv_tv,total,equity,equity/diluted_shares)):
        return invalid('El valor calculado excede el rango numérico admitido.',projections)
    if equity<0:
        warnings.append('El valor del patrimonio es negativo antes de aplicar responsabilidad limitada. El valor por acción se acota a cero.')
    intrinsic = max(0.0,equity/diluted_shares)
    price = float(current_price) if _finite(current_price) and current_price>0 else 0.0
    return DCFResult(model_name, True, ke=ke, wacc=wacc, terminal_growth=terminal_growth,
                     projections=projections,sum_pv_fcf=pv_flows,terminal_value=terminal,pv_terminal_value=pv_tv,
                     tv_pct_of_ev=(pv_tv/total*100 if total>0 else None),enterprise_value=total if mode is FlowType.FCFF else None,
                     cash=cash if mode is FlowType.FCFF else None,total_debt=total_debt if mode is FlowType.FCFF else None,
                     equity_value=equity,diluted_shares=diluted_shares,intrinsic_value=intrinsic,current_price=price,
                     upside_pct=(intrinsic/price-1)*100 if price else None,
                     margin_of_safety_pct=(1-price/intrinsic)*100 if price and intrinsic>0 else None,
                     warnings=warnings,flow_type=mode,discount_rate=discount)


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
    *,
    flow_type: FlowType = FlowType.FCFF,
    explicit_flows: Optional[List[float]] = None,
) -> pd.DataFrame:
    """
    Construye una matriz 2D (filas: WACC, columnas: g) con el valor intrínseco por acción.
    La misma validación que el modelo marca las combinaciones inválidas como NaN.
    """
    wacc_grid = [base_wacc + i * wacc_step for i in range(-n_steps, n_steps + 1)]
    g_grid = [base_g + j * g_step for j in range(-n_steps, n_steps + 1)]

    matrix = pd.DataFrame(
        index=[f"{w:.2%}" for w in wacc_grid],
        columns=[f"{g:.2%}" for g in g_grid],
        dtype=float,
    )

    for w in wacc_grid:
        for g in g_grid:
            result = compute_dcf('sens', fcf_base, growth_rates, w, w, g, cash, total_debt,
                                 diluted_shares, current_price, flow_type=flow_type, explicit_flows=explicit_flows)
            matrix.loc[f"{w:.2%}",f"{g:.2%}"] = result.intrinsic_value if result.valid else np.nan

    matrix.index.name = f"{FlowType(flow_type).rate_label} / g"
    return matrix


def _fmt_scale(val: float) -> str:
    """Formatea magnitudes en B (miles de millones) o M (millones) según escala."""
    if abs(val) >= 1e9:
        return f"{val / 1e9:,.2f}B"
    return f"{val / 1e6:,.2f}M"


def build_comparison_table(results: List[DCFResult]) -> pd.DataFrame:
    """Show the basis and applied rate; distinguish a non-applicable bridge from missing data."""
    rows = []
    for r in results:
        valid = r.valid
        rows.append({
            'Modelo':r.model_name, 'Flujo':r.flow_type.value,
            'Ke':f'{r.ke:.2%}' if _finite(r.ke) and r.ke>0 else 'N/D',
            'WACC':f'{r.wacc:.2%}' if _finite(r.wacc) and r.wacc>0 else 'N/D',
            'Tasa aplicada':f'{r.flow_type.rate_label} {r.discount_rate:.2%}' if _finite(r.discount_rate) else 'N/D',
            'PV(flujos)':_fmt_scale(r.sum_pv_fcf) if valid else 'N/D',
            'PV(terminal)':_fmt_scale(r.pv_terminal_value) if valid else 'N/D',
            '% terminal / valor':f'{r.tv_pct_of_ev:.1f}%' if valid and _finite(r.tv_pct_of_ev) else 'N/D',
            'Enterprise Value':('No aplica' if r.flow_type is FlowType.FCFE else _fmt_scale(r.enterprise_value) if valid else 'N/D'),
            'Equity Value':_fmt_scale(r.equity_value) if valid else 'N/D',
            'Valor Intrínseco':f'{r.intrinsic_value:,.2f}' if valid else 'N/D',
            'Margen Seg. (%)':f'{r.margin_of_safety_pct:+.1f}%' if valid and _finite(r.margin_of_safety_pct) else 'N/D',
            'Upside (%)':f'{r.upside_pct:+.1f}%' if valid and _finite(r.upside_pct) else 'N/D',
        })
    return pd.DataFrame(rows)
