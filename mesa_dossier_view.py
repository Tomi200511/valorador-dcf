"""Render the prepared Mesa dossier without contacting an AI service."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
import streamlit as st

from mesa_dossier import DOSSIER, SOURCES, card, mix
from mesa_research import CONTENT, KINDS, SOURCES as REVIEW_SOURCES, reading as reviewed_reading

REPORT_CARDS = {
    'resumen': 'Resumen', 'negocio': 'Modelo de negocio', 'industria': 'Comparables',
    'riesgos': 'Riesgos', 'contexto': 'Contexto reciente', 'beneficios': 'Calidad del negocio',
    'crecimiento': 'Evolución financiera', 'escenarios': 'Escenarios e informe', 'conclusion': 'Documentos',
}


def current_cutoff():
    return datetime.now(ZoneInfo('America/New_York')).date()


def report_with_review(packet, cik, cutoff):
    """Enrich a new report packet with reviewed claims. No changes to the manual report."""
    hosts = set(packet['sourceHosts'])
    for section, view in REPORT_CARDS.items():
        section_data = packet['modes']['report'][section]
        result = card(cik, view, cutoff)
        if not result:
            continue
        title, evidence, reading, period, refs = result
        for sid, (label, published, url) in refs.items():
            packet['sources'][sid] = dict(label=label, published=published, url=url)
            hosts.add(urlsplit(url).hostname)
        narrative = 'review_' + section
        packet['claims'][narrative] = {'info': title + '. ' + evidence, 'class': 'Lectura documentada', 'period': period, 'source': list(refs)}
        followup = narrative + '_signal'
        packet['claims'][followup] = {'info': reading, 'class': 'Interpretación y qué seguir', 'period': period, 'source': list(refs)}
        section_data['required'][:0] = [narrative, followup]
        section_data['allowed'][:0] = [narrative, followup]
    packet['sourceHosts'] = sorted(hosts)
    return packet


def render_overview(profile, section, cutoff):
    cik = int(profile['cik'])
    if cik not in DOSSIER:
        return
    detailed = reviewed_reading(cik, section, cutoff)
    result = card(cik, section, cutoff)
    with st.container(border=True, key='mn_review'):
        st.caption(f'ANÁLISIS PREPARADO · {cutoff:%d/%m/%Y} · Piloto Apple y Ferrari')
        if detailed:
            _render_reading(detailed)
            if section == 'Modelo de negocio' and (data := mix(cik, cutoff)):
                _mix_chart(cik, data)
            return
        if not result:
            st.info('N/D: no hay una lectura revisada y vigente de este apartado al corte mostrado. Las cuentas y los documentos originales siguen disponibles.')
            return
        title, evidence, reading, period, refs = result
        st.markdown('#### '+title)
        st.caption(period)
        st.write(evidence)
        st.write('**Cómo interpretarlo.** '+reading)
        for label, published, url in refs.values():
            st.markdown(f'[{label} · {published}]({url})')
        if section == 'Modelo de negocio':
            data = mix(cik, cutoff)
            if data:
                _mix_chart(cik, data)


def _render_reading(data):
    st.markdown('#### ' + data.title)
    st.write(data.lead)
    for claim in data.claims:
        st.markdown('**' + claim.title + '**')
        st.caption(f'{KINDS[claim.kind]} · {claim.period}')
        st.write(claim.text)
        links = [f'[{s.label} · {s.published}]({s.url})' for ref in claim.refs if (s := REVIEW_SOURCES[ref])]
        st.markdown(' · '.join(links))
    st.info('Qué seguir: ' + data.watch)
    if data.gap:
        st.caption(data.gap)


def _mix_chart(cik, data):
    title, unit, dates, groups, totals, sid = data
    st.markdown('**'+title+'**')
    fig = go.Figure()
    for idx, (period, color) in enumerate(zip(dates, ('#829ab9', '#2955a1'))):
        values = [row[idx+1] for row in groups]
        fig.add_bar(y=[row[0] for row in groups], x=values, name=period, orientation='h', marker_color=color,
                    customdata=[(total / totals[idx] * 100) for total in values],
                    hovertemplate='%{y}<br>%{x:,.0f} '+unit+' (%{customdata:.1f} % del total)<extra>'+period+'</extra>')
    fig.update_layout(height=280, margin=dict(l=6, r=14, t=9, b=10), barmode='group', separators=',.',
                      xaxis=dict(title=unit, rangemode='tozero', gridcolor='#e7edf4'),
                      yaxis=dict(autorange='reversed', automargin=True), legend=dict(orientation='h',y=-.22))
    st.plotly_chart(fig, config={'displayModeBar':False}, key=f'mn_mix_{cik}')
    label, published, url = SOURCES[sid]
    with st.expander('Ver datos del gráfico'):
        st.dataframe([{'Categoría': row[0], dates[0]: row[1], dates[1]: row[2], 'Unidad': unit} for row in groups]+
                     [{'Categoría': 'Total', dates[0]: totals[0], dates[1]: totals[1], 'Unidad': unit}], hide_index=True, width='stretch')
    st.caption('Porcentajes calculados sobre las ventas totales de cada periodo. No son cuotas de mercado ni márgenes.')
    st.markdown(f'Fuente del gráfico: [{label} · {published}]({url})')
