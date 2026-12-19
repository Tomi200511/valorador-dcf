"""Display date, source, formula and N/D beside each group of basic ratios."""
import streamlit as st

from mesa_basic_ratios import DEFS, GROUPS, metrics
from mesa_sec_native import company_facts


def render_basic_ratios(profile, series, group, *, filing=None):
    """On the states screen match the selected year, never the latest one implicitly."""
    filing = filing or next(iter(profile.get('annual', ())), None)
    match = next((r for r in series if filing and r.get('url') == filing['url'] and r.get('end') == filing['end']), None)
    facts = None
    if match and 'current' in GROUPS[group]:
        try:
            facts = company_facts(profile['cik'])
        except ValueError:
            pass
    ratios = metrics(match, filing, facts)
    with st.container(border=True, key='mn_ratios_'+group):
        st.markdown('#### Ratios básicos SEC')
        if filing:
            st.caption(f"Cierre anual · {filing['end']} · presentado {filing['filed']} · {filing['form']}")
        else:
            st.caption('N/D: no hay un informe anual identificado.')
        for col,key in zip(st.columns(len(GROUPS[group])),GROUPS[group]):
            spec = DEFS[key]; value = ratios[key]
            display = 'N/D' if value is None else f'{value:.2f}'.replace('.',',') + (' %' if spec.unit == '%' else '×')
            with col:
                st.metric(spec.label, display)
                st.caption(spec.formula)
        if filing:
            st.markdown(f"[Fuente: documento original SEC · {filing['form']}]({filing['url']})")
        st.caption('Cálculos de un solo ejercicio, no TTM. N/D si falta una partida válida. Pasivos no equivale a deuda financiera; caja tras CapEx no es FCFF ni FCFE.')
