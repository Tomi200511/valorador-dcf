"""Basic annual ratios of the native Mesa; no market prices or valuation inputs."""
from __future__ import annotations

from collections import namedtuple

from mesa_sec_native import UNIT, finite, sec_date

Ratio = namedtuple('Ratio', 'label unit formula')
DEFS = {
    'gross': Ratio('Margen bruto', '%', 'Beneficio bruto / ingresos'),
    'operating': Ratio('Margen operativo', '%', 'Resultado operativo (EBIT) / ingresos'),
    'cash_on_sales': Ratio('Caja operativa / ventas', '%', 'Flujo operativo (CFO) / ingresos'),
    'capex': Ratio('CapEx / ventas', '%', 'Compras de inmovilizado / ingresos'),
    'fcf': Ratio('Margen de caja tras CapEx', '%', '(CFO − compras de inmovilizado) / ingresos'),
    'cash_to_ebit': Ratio('Caja operativa / EBIT', 'x', 'Flujo operativo (CFO) / resultado operativo'),
    'cash_assets': Ratio('Efectivo / activos', '%', 'Efectivo y equivalentes / activos totales'),
    'liabilities': Ratio('Pasivos / activos', '%', 'Pasivos totales / activos totales'),
    'current': Ratio('Liquidez corriente', 'x', 'Activos corrientes / pasivos corrientes'),
}
GROUPS = {
    'summary': ('operating', 'cash_on_sales', 'liabilities'),
    'financial': ('gross', 'operating', 'capex'),
    'statements': ('current', 'cash_assets', 'liabilities'),
    'quality': ('cash_on_sales', 'fcf', 'cash_to_ebit'),
}
CURRENT_TAGS = {
    'us-gaap': ('AssetsCurrent', 'LiabilitiesCurrent'),
    'ifrs-full': ('CurrentAssets', 'CurrentLiabilities'),
}


def _ratio(a, b, *, scale=100, nonnegative=False):
    if not finite(a) or not finite(b) or b <= 0 or (nonnegative and a < 0):
        return None
    result = a / b * scale
    return result if finite(result) else None


def _fact_at_close(facts, filing, row, tag):
    taxonomy, unit = row.get('taxonomy'), row.get('currency')
    if not isinstance(unit, str) or not UNIT.fullmatch(unit):
        return None
    rows = facts.get(taxonomy, {}).get(tag, {}).get('units', {}).get(unit, [])
    vals = {q['val'] for q in rows if isinstance(q, dict) and not q.get('start') and finite(q.get('val'))
            and q.get('end') == filing['end'] and q.get('accn') == filing['accession']
            and q.get('form') == filing['form'] and q.get('filed') == filing['filed']}
    return next(iter(vals)) if len(vals) == 1 else None


def metrics(row, filing, facts=None):
    """Inputs share the same EDGAR filing and currency. Do not replace an absent balance line."""
    unavailable = {name: None for name in DEFS}
    if (not row or not filing or row.get('end') != filing.get('end') or row.get('url') != filing.get('url')
            or not isinstance(row.get('currency'), str) or not UNIT.fullmatch(row['currency'])):
        return unavailable
    basis = row.get('basis', {})
    def fact(key):
        return row.get(key) if basis.get(key) else None
    start, end = sec_date(row.get('start')), sec_date(row.get('end'))
    annual = start and end and 350 <= (end - start).days <= 380
    sales = fact('revenue') if annual else None
    liquid = None
    if facts is not None and (tags := CURRENT_TAGS.get(row.get('taxonomy'))):
        current_a, current_l = (_fact_at_close(facts, filing, row, tag) for tag in tags)
        liquid = _ratio(current_a, current_l, scale=1, nonnegative=True)
    return {
        'gross': _ratio(fact('gross'), sales),
        'operating': _ratio(fact('operating'), sales),
        'cash_on_sales': _ratio(fact('operating_cash'), sales),
        'capex': _ratio(fact('capex'), sales, nonnegative=True),
        'fcf': _ratio(fact('fcf'), sales),
        'cash_to_ebit': _ratio(fact('operating_cash'), fact('operating') if annual else None, scale=1),
        'cash_assets': _ratio(fact('cash'), fact('assets'), nonnegative=True),
        'liabilities': _ratio(fact('liabilities'), fact('assets'), nonnegative=True),
        'current': liquid,
    }
