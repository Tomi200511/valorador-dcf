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
from math import fsum, isfinite
from numbers import Real
from typing import List, Optional

import numpy as np
import pandas as pd

from dcf_equity import BridgeContext


class FlowType(StrEnum):
    FCFF = 'FCFF'
    FCFE = 'FCFE'

    @property
    def rate_label(self) -> str:
        return 'WACC' if self is FlowType.FCFF else 'Ke'


class DCFError(StrEnum):
    FLOW_TYPE_INVALID = 'FLOW_TYPE_INVALID'
    SHARES_INVALID = 'SHARES_INVALID'
    BRIDGE_INCOMPLETE = 'BRIDGE_INCOMPLETE'
    RATE_INVALID = 'RATE_INVALID'
    G_INVALID = 'G_INVALID'
    RATE_NOT_ABOVE_G = 'RATE_NOT_ABOVE_G'
    FLOW_INVALID = 'FLOW_INVALID'
    TERMINAL_FLOW_NONPOSITIVE = 'TERMINAL_FLOW_NONPOSITIVE'
    NONFINITE_VALUE = 'NONFINITE_VALUE'
    MODEL_UNAVAILABLE = 'MODEL_UNAVAILABLE'


def _finite(value: object) -> bool:
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _optional(value: object) -> float | None:
    return float(value) if _finite(value) else None


def _five(values):
    try:
        if isinstance(values, (str, bytes, dict)) or len(values) != 5:
            return None
        vals = list(values)
        if len(vals) == 5 and all(_finite(x) for x in vals):
            return [float(x) for x in vals]
    except (TypeError, ValueError, OverflowError):
        pass
    return None


@dataclass(frozen=True)
class TerminalCheck:
    error_code: DCFError | None = None
    flow_6: float | None = None
    value_at_5: float | None = None

    @property
    def valid(self) -> bool:
        return self.error_code is None


def validate_gordon(rate: float, g: float, flow_5: float) -> TerminalCheck:
    """Pure numerical check. Economic sustainability must be assessed separately."""
    if not _finite(rate) or rate <= 0:
        return TerminalCheck(DCFError.RATE_INVALID)
    if not _finite(g) or g <= -1:
        return TerminalCheck(DCFError.G_INVALID)
    if rate <= g:
        return TerminalCheck(DCFError.RATE_NOT_ABOVE_G)
    if not _finite(flow_5):
        return TerminalCheck(DCFError.NONFINITE_VALUE)
    flow_6 = float(flow_5) * (1 + float(g))
    if not _finite(flow_6):
        return TerminalCheck(DCFError.NONFINITE_VALUE)
    if flow_6 <= 0:
        return TerminalCheck(DCFError.TERMINAL_FLOW_NONPOSITIVE)
    terminal = flow_6 / (float(rate) - float(g))
    if not _finite(terminal):
        return TerminalCheck(DCFError.NONFINITE_VALUE)
    return TerminalCheck(flow_6=flow_6, value_at_5=terminal)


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
    sum_pv_fcf: Optional[float] = None
    terminal_value: Optional[float] = None
    pv_terminal_value: Optional[float] = None
    tv_pct_of_ev: Optional[float] = None
    enterprise_value: Optional[float] = None
    cash: Optional[float] = None
    total_debt: Optional[float] = None
    equity_value: Optional[float] = None
    diluted_shares: Optional[float] = None
    intrinsic_value: Optional[float] = None
    current_price: Optional[float] = None
    upside_pct: Optional[float] = None
    margin_of_safety_pct: Optional[float] = None
    warnings: List[str] = field(default_factory=list)
    flow_type: Optional[FlowType] = FlowType.FCFF
    discount_rate: Optional[float] = None
    error_code: Optional[DCFError] = None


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
    bridge_context: BridgeContext | None = None,
) -> DCFResult:
    """Discount a named basis; FCFF uses WACC and an EV bridge, FCFE uses Ke directly."""
    try:
        mode = FlowType(flow_type)
    except (ValueError, TypeError):
        return DCFResult(model_name, False, error_message='Tipo de flujo no admitido: elige FCFF o FCFE.',
                         flow_type=None, error_code=DCFError.FLOW_TYPE_INVALID)
    discount = _optional(wacc if mode is FlowType.FCFF else ke)
    price = float(current_price) if _finite(current_price) and current_price > 0 else None
    warnings = []

    def invalid(code, message, projections=None):
        return DCFResult(model_name, False, error_message=message, error_code=code,
                         ke=ke, wacc=wacc, flow_type=mode, discount_rate=discount,
                         terminal_growth=terminal_growth, current_price=price,
                         projections=projections if projections is not None else pd.DataFrame(), warnings=warnings)

    if bridge_context is None and (not _finite(diluted_shares) or diluted_shares <= 0):
        return invalid(DCFError.SHARES_INVALID, 'El número de acciones debe ser finito y mayor que cero.')
    if bridge_context is None and mode is FlowType.FCFF and not all(_finite(v) and v >= 0 for v in (cash, total_debt)):
        return invalid(DCFError.BRIDGE_INCOMPLETE, 'El FCFF necesita caja y deuda financiera válidas para pasar de EV a patrimonio.')
    if explicit_flows is not None:
        flows = _five(explicit_flows)
        if flows is None:
            return invalid(DCFError.FLOW_INVALID, f'Introduce cinco flujos anuales {mode.value} finitos.')
        growth = [None] + [_optional(flows[i] / flows[i-1] - 1) if flows[i-1] > 0 else None for i in range(1,5)]
    else:
        growth = _five(growth_rates)
        if growth is None or any(g < -1 for g in growth):
            return invalid(DCFError.FLOW_INVALID, 'Se requieren cinco tasas de crecimiento anuales finitas, ninguna inferior a −100 %.')
        if not _finite(fcf_base):
            return invalid(DCFError.FLOW_INVALID, f'Introduce una base {mode.value}; CFO − CapEx histórico no se copia automáticamente.')
        flows, prev = [], float(fcf_base)
        for g in growth:
            prev *= 1+g
            flows.append(prev)
        if fcf_base <= 0:
            warnings.append('Una base negativa no se recupera por multiplicación. Introduce cinco flujos explícitos si puedes justificar la recuperación.')
    if not all(_finite(f) for f in flows):
        return invalid(DCFError.NONFINITE_VALUE, 'La proyección excede el rango numérico admitido.')
    check = validate_gordon(discount, terminal_growth, flows[-1])
    if not check.valid:
        messages = {
            DCFError.RATE_INVALID: f'La tasa {mode.rate_label} debe ser finita y positiva para usar Gordon.',
            DCFError.RATE_NOT_ABOVE_G: f'La tasa {mode.rate_label} debe ser mayor que g para usar Gordon.',
            DCFError.G_INVALID: 'El crecimiento perpetuo debe ser finito y superior al −100 %.',
            DCFError.TERMINAL_FLOW_NONPOSITIVE: f'Gordon no es aplicable: el {mode.value} terminal debe ser positivo. Revisa los flujos de recuperación.',
            DCFError.NONFINITE_VALUE: 'El valor terminal excede el rango numérico admitido.',
        }
        return invalid(check.error_code, messages[check.error_code])
    terminal = check.value_at_5
    if discount - terminal_growth < .005:
        warnings.append(f'El diferencial {mode.rate_label} − g es inferior a 50 pb: el valor terminal es muy sensible.')
    dfactor = 1.0 / (1.0 + discount)
    factors = [dfactor ** i for i in range(1, 6)]
    pvs = [flow * factor for flow,factor in zip(flows, factors)]
    projections = pd.DataFrame([
        {'Año':f'Año {i}', 'Crecimiento':g, 'FCF_Proyectado':flow, 'Factor_Descuento':factor, 'PV_FCF':pv}
        for i,(flow,g,factor,pv) in enumerate(zip(flows,growth,factors,pvs),1)
    ])
    try:
        pv_flows = fsum(pvs)
        pv_tv = terminal * factors[-1]
        total = fsum((pv_flows, pv_tv))
        if not all(_finite(n) for n in (pv_flows,pv_tv,total)):
            raise OverflowError
        if mode is FlowType.FCFF and bridge_context is not None:
            bridge = bridge_context.apply(total)
            equity = bridge.equity_common
            if equity is None:
                partial = invalid(DCFError.BRIDGE_INCOMPLETE,
                                  'EV calculado. Patrimonio y valor por acción en N/D: revisa las partidas y el tratamiento de arrendamientos del puente.', projections)
                partial.sum_pv_fcf,partial.pv_terminal_value,partial.terminal_value = pv_flows,pv_tv,terminal
                partial.enterprise_value = total
                return partial
        else:
            equity = fsum((total, float(cash), -float(total_debt))) if mode is FlowType.FCFF else total
        if not _finite(diluted_shares) or diluted_shares <= 0:
            partial = invalid(DCFError.SHARES_INVALID,
                              'Valor por acción en N/D: falta un conteo puntual de acciones aplicable al corte.', projections)
            partial.sum_pv_fcf,partial.pv_terminal_value,partial.terminal_value = pv_flows,pv_tv,terminal
            partial.enterprise_value = total if mode is FlowType.FCFF else None
            partial.equity_value = equity
            return partial
        raw_per_share = equity / float(diluted_shares)
    except (OverflowError, ValueError):
        return invalid(DCFError.NONFINITE_VALUE, 'El valor calculado excede el rango numérico admitido.', projections)
    if not all(_finite(n) for n in (pv_flows,pv_tv,total,equity,raw_per_share)):
        return invalid(DCFError.NONFINITE_VALUE, 'El valor calculado excede el rango numérico admitido.', projections)
    if equity < 0:
        warnings.append('El valor del patrimonio es negativo antes de aplicar responsabilidad limitada. El valor por acción se acota a cero.')
    intrinsic = max(0.0, raw_per_share)
    return DCFResult(model_name, True, ke=ke, wacc=wacc, terminal_growth=terminal_growth,
                     projections=projections,sum_pv_fcf=pv_flows,terminal_value=terminal,pv_terminal_value=pv_tv,
                     tv_pct_of_ev=_optional(pv_tv / total * 100) if total > 0 else None,
                     enterprise_value=total if mode is FlowType.FCFF else None,
                     cash=cash if mode is FlowType.FCFF else None,total_debt=total_debt if mode is FlowType.FCFF else None,
                     equity_value=equity,diluted_shares=diluted_shares,intrinsic_value=intrinsic,current_price=price,
                     upside_pct=_optional((intrinsic/price-1)*100) if price else None,
                     margin_of_safety_pct=_optional((1-price/intrinsic)*100) if price and intrinsic>0 else None,
                     warnings=warnings,flow_type=mode,discount_rate=discount)


def valuation_snapshot(result: DCFResult) -> dict:
    """Strictly serializable result for future export and diagnostics. No export UI."""
    return {'valid':result.valid, 'error_code':result.error_code.value if result.error_code else None,
            'error_message':result.error_message, 'flow_type':result.flow_type.value if result.flow_type else None,
            'discount_rate':_optional(result.discount_rate), 'terminal_growth':_optional(result.terminal_growth),
            'terminal_value':_optional(result.terminal_value),
            'enterprise_value':_optional(result.enterprise_value),
            'equity_value':_optional(result.equity_value),
            'intrinsic_value':_optional(result.intrinsic_value) if result.valid else None}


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
    bridge_context: BridgeContext | None = None,
) -> pd.DataFrame:
    """
    Construye una matriz 2D (filas: WACC, columnas: g) con el valor intrínseco por acción.
    La misma validación que el modelo marca las combinaciones inválidas como NaN.
    """
    if (isinstance(n_steps, bool) or not isinstance(n_steps, int) or not 0 <= n_steps <= 30
            or not all(_finite(x) for x in (base_wacc, base_g, wacc_step, g_step))
            or wacc_step <= 0 or g_step <= 0):
        raise ValueError('Usa una rejilla finita con pasos positivos.')
    wacc_grid = [float(base_wacc) + i * float(wacc_step) for i in range(-n_steps, n_steps + 1)]
    g_grid = [float(base_g) + j * float(g_step) for j in range(-n_steps, n_steps + 1)]
    if not all(_finite(x) for x in (*wacc_grid, *g_grid)):
        raise ValueError('La rejilla excede el rango numérico admitido.')

    def grid_labels(numbers):
        for precision in (2, 4, 8, 12):
            labels = [f'{x:.{precision}%}' for x in numbers]
            if len(set(labels)) == len(labels):
                return labels
        # Large or very close floats can still have identical formatted values.
        return [f'{x:.15e} (punto {i+1})' for i,x in enumerate(numbers)]

    vals = np.full((len(wacc_grid), len(g_grid)), np.nan)
    codes = []
    for i,w in enumerate(wacc_grid):
        row_codes = []
        for j,g in enumerate(g_grid):
            result = compute_dcf('sens', fcf_base, growth_rates, w, w, g, cash, total_debt,
                                 diluted_shares, current_price, flow_type=flow_type, explicit_flows=explicit_flows, bridge_context=bridge_context)
            if result.valid:
                vals[i,j] = result.intrinsic_value
            row_codes.append(result.error_code.value if result.error_code else None)
        codes.append(row_codes)
    matrix = pd.DataFrame(vals,index=grid_labels(wacc_grid),columns=grid_labels(g_grid))
    try:
        matrix.index.name = f'{FlowType(flow_type).rate_label} / g'
    except (ValueError, TypeError):
        matrix.index.name = 'Tasa / g'
    matrix.attrs['error_codes'] = codes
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
            'Modelo':r.model_name, 'Flujo':r.flow_type.value if r.flow_type else 'N/D',
            'Ke':f'{r.ke:.2%}' if _finite(r.ke) and r.ke>0 else 'N/D',
            'WACC':f'{r.wacc:.2%}' if _finite(r.wacc) and r.wacc>0 else 'N/D',
            'Tasa aplicada':f'{r.flow_type.rate_label} {r.discount_rate:.2%}' if r.flow_type and _finite(r.discount_rate) and r.discount_rate > 0 else 'N/D',
            'PV(flujos)':_fmt_scale(r.sum_pv_fcf) if _finite(r.sum_pv_fcf) else 'N/D',
            'PV(terminal)':_fmt_scale(r.pv_terminal_value) if _finite(r.pv_terminal_value) else 'N/D',
            '% terminal / valor':f'{r.tv_pct_of_ev:.1f}%' if valid and _finite(r.tv_pct_of_ev) else 'N/D',
            'Enterprise Value':('No aplica' if r.flow_type is FlowType.FCFE else _fmt_scale(r.enterprise_value) if _finite(r.enterprise_value) else 'N/D'),
            'Equity Value':_fmt_scale(r.equity_value) if _finite(r.equity_value) else 'N/D',
            'Valor Intrínseco':f'{r.intrinsic_value:,.2f}' if valid else 'N/D',
            'Margen Seg. (%)':f'{r.margin_of_safety_pct:+.1f}%' if valid and _finite(r.margin_of_safety_pct) else 'N/D',
            'Upside (%)':f'{r.upside_pct:+.1f}%' if valid and _finite(r.upside_pct) else 'N/D',
        })
    return pd.DataFrame(rows)
