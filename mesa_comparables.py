"""Native, SEC-sourced comparison of closed fiscal years. No market data input."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from mesa_sec_native import company, finite, sec_date

MAX_GAP = 120
RATIOS = (
    ('operating', 'revenue', 'Margen EBIT', 'Resultado operativo por cada 100 de ingresos.'),
    ('net', 'revenue', 'Margen neto', 'Beneficio consolidado por cada 100 de ingresos. No se sustituye por el atribuible a la dominante.'),
    ('operating_cash', 'revenue', 'Flujo operativo / ventas', 'Caja de las operaciones por cada 100 de ingresos. El circulante puede hacer que difiera del margen neto.'),
    ('capex', 'revenue', 'Capex / ventas', 'Compras de inmovilizado por cada 100 de ingresos. No incluye todas las posibles inversiones.'),
    ('cash', 'assets', 'Caja / activos', 'Efectivo y equivalentes por cada 100 de activos al cierre.'),
    ('liabilities', 'assets', 'Pasivos / activos', 'Pasivos totales por cada 100 de activos al cierre. No equivale a deuda financiera.'),
    ('gross', 'revenue', 'Margen bruto', 'Ingresos menos coste de las ventas, dividido por ingresos.'),
    ('fcf', 'revenue', 'Margen FCL', 'Flujo operativo menos compras de inmovilizado, dividido por ingresos.'),
)


def ratio(row, spec):
    if not row:
        return None
    num, den = spec[:2]
    a, b = row.get(num), row.get(den)
    if num == 'net' and row.get('basis', {}).get('net') not in ('ProfitLoss', 'NetIncomeLoss'):
        return None
    return 100 * a / b if finite(a) and finite(b) and b > 0 else None


def closing_gap(a, b):
    start, end = (sec_date(row.get('end')) if row else None for row in (a, b))
    return abs((start - end).days) if start and end else None


def aligned(row, candidates):
    """Nearest date, not same calendar year. Prefer the later close on a tie (input is newest first)."""
    matches = [(gap, r) for r in candidates if (gap := closing_gap(row, r)) is not None and gap <= MAX_GAP]
    return min(matches, key=lambda p: p[0])[1] if matches else None


def comparable_rows(rows):
    return [r for r in rows if r.get('start') and r.get('currency') and finite(r.get('revenue')) and r['revenue'] > 0]


@lru_cache(maxsize=1)
def _catalog():
    # Parse the existing reviewed list as JSON. Never execute the legacy HTML.
    asset = Path(__file__).with_name('mesa_publica.html').read_text(encoding='utf-8')
    raw, _ = json.JSONDecoder().raw_decode(asset.partition('const PEER_CATALOG=')[2])
    return tuple((row['ticker'], row['sic']) for row in raw)


def _period(r):
    return f'{r["start"]} a {r["end"]}' if r else 'Sin periodo comparable'


def _history_chart(own, peers, selected, ticker, other):
    own = list(reversed(own))
    matched = [aligned(r, peers) for r in own]
    fig = go.Figure()
    for symbol, rows, color in ((ticker, own, '#2955a1'), (other, matched, '#167554')):
        if not symbol:
            continue
        values = [ratio(r, selected) for r in rows]
        # Never connect across changes in taxonomy, currency, or component definition.
        x, y, groups, details = [], [], [], []
        for origin, r, v in zip(own, rows, values):
            basis = tuple(r['basis'].get(k) for k in selected[:2]) + (r['taxonomy'], r['currency']) if r else None
            if groups and basis != groups[-1]:
                x.append(origin['end']); y.append(None); details.append('')
            x.append(origin['end']); y.append(v); details.append(_period(r)); groups.append(basis)
        if any(v is not None for v in y):
            fig.add_scatter(x=x, y=y, customdata=details, name=symbol, mode='lines+markers', connectgaps=False,
                            line={'width': 2.5, 'color': color}, hovertemplate='%{customdata}<br>%{y:.2f} %<extra>%{fullData.name}</extra>')
    if not fig.data:
        return
    fig.update_layout(height=305, separators=',.', margin={'t': 15, 'b': 15, 'l': 12, 'r': 12},
                      yaxis_title='%', xaxis={'type': 'category', 'title': 'Cierre del emisor analizado'},
                      legend={'orientation': 'h', 'y': 1.12})
    st.plotly_chart(fig, config={'displayModeBar': False}, key='mn_peer_history')


def render_comparables(profile, issuer, directory, get_series):
    ticker = issuer['ticker']
    st.subheader('Ratios y comparables SEC')
    st.caption('Compara cierres anuales y revisa el informe de cada cifra. No se mezclan trimestres, TTM ni cotizaciones con las cuentas anuales.')
    base = comparable_rows(get_series(profile))
    if not base:
        st.info('No se encontró un ejercicio completo con ingresos etiquetados. Los estados literales siguen disponibles.')
        return
    ident = str(profile['cik'])
    first, second = st.columns(2)
    by_date = {r['end']: r for r in base}
    with first:
        end = st.selectbox('Ejercicio de '+ticker, list(by_date), format_func=lambda e: _period(by_date[e]), key='mn_com_year_'+ident)
    with second:
        kind = st.selectbox('Ratio en el gráfico', list(range(len(RATIOS))), format_func=lambda i: RATIOS[i][2], key='mn_com_ratio_'+ident)
    st.caption(RATIOS[kind][3])
    sic = profile.get('sic_code')
    suggestions = [t for t, industry in _catalog() if sic and industry == sic and t in directory and directory[t]['cik'] != ident]
    options = suggestions + [t for t, reg in directory.items() if t not in suggestions and reg['cik'] != ident]
    other = st.selectbox('Buscar comparable por ticker o nombre', options, index=None, placeholder='Selecciona otro emisor SEC',
                         format_func=lambda t: t+' · '+directory[t]['title']+(' · SIC sugerido' if t in suggestions else ''), key='mn_com_peer_'+ident)
    if suggestions:
        st.caption('Sugerencias al principio de la lista: selección de emisores del catálogo con el mismo SIC. No es una lista de todo el sector.')
    a = by_date[end]
    b, peers = None, []
    if other:
        try:
            peer = company(directory[other]['cik'])
            pc = peer.get('sic_code', '')
            if pc.isdigit() and 6000 <= int(pc) <= 6999:
                st.info('Este emisor financiero queda fuera de la comparación contable. Sus estados originales siguen en la ficha de empresa.')
            else:
                peers = comparable_rows(get_series(peer))
                if sic and pc and pc != sic:
                    st.info('El SIC de '+other+' es distinto. Es una comparación exploratoria, no una comparación dentro del sector.')
                elif not sic or not pc:
                    st.info('No se ha podido verificar que las dos empresas tengan el mismo SIC.')
        except ValueError:
            st.warning('No se pudo abrir el expediente del comparable en la SEC.')
    if peers:
        by_peer_date = {r['end']: r for r in peers}
        chosen = st.selectbox('Ejercicio de '+other, ['auto', *by_peer_date],
                              format_func=lambda e: 'Automático · cierre más próximo (máx. 120 días)' if e == 'auto' else _period(by_peer_date[e]),
                              key='mn_com_date_'+ident+'_'+other)
        b = aligned(a, peers) if chosen == 'auto' else by_peer_date[chosen]
        if not b:
            st.warning('Sin cierre anual a 120 días o menos. Elige otro ejercicio o revisa el comparable por separado.')
        elif (gap := closing_gap(a, b)) and gap > MAX_GAP:
            st.warning(f'Cierres separados por {gap} días. Se muestran como lecturas independientes; el gráfico no fuerza ese emparejamiento.')
        elif gap:
            st.caption(f'Cierres separados por {gap} días. Comprueba ambas fechas y la mezcla de negocio.')
        if b and a['taxonomy'] != b['taxonomy']:
            st.caption(f'Normas de las publicaciones: {a["taxonomy"]} y {b["taxonomy"]}. Los criterios contables y el calendario fiscal pueden diferir.')
    cols = {ticker+' · '+a['end']: [ratio(a, spec) for spec in RATIOS]}
    if b:
        cols[other+' · '+b['end']] = [ratio(b, spec) for spec in RATIOS]
    st.dataframe(pd.DataFrame(cols,index=[spec[2] for spec in RATIOS]).map(lambda v: 'N/D' if pd.isna(v) else f'{v:.2f} %'.replace('.',',')), width='stretch')
    st.link_button('Informe SEC '+ticker+' · '+_period(a), a['url'])
    if b:
        st.link_button('Informe SEC '+other+' · '+_period(b), b['url'])
    _history_chart(base, peers, RATIOS[kind], ticker, other)
    if peers:
        with st.expander('Ver fechas emparejadas en el gráfico'):
            st.dataframe([{'Empresa':_period(r),'Comparable':_period(aligned(r,peers))} for r in base], hide_index=True)
    with st.expander('Método y límites de los ratios'):
        for _, _, label, note in RATIOS:
            st.write('**'+label+'**: '+note)
        st.caption('Coincidir en SIC no hace equivalentes a dos negocios. No es una media sectorial ni un ranking. El PER y EV/EBITDA de mercado no se incluyen por licencia.')
