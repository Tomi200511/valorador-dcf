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
    'caja': 'Estados contables',
}


def current_cutoff():
    return datetime.now(ZoneInfo('America/New_York')).date()


def report_with_review(packet, cik, cutoff):
    """Enrich a new report packet with reviewed claims. No changes to the manual report."""
    hosts = set(packet['sourceHosts'])
    for section, view in REPORT_CARDS.items():
        section_data = packet['modes']['report'][section]
        prepared = reviewed_reading(cik, view, cutoff)
        if prepared:
            wanted = []
            for n, claim in enumerate(prepared.claims, 1):
                refs = []
                for ref in claim.refs:
                    source = REVIEW_SOURCES[ref]
                    sid = 'researched_' + ref
                    packet['sources'][sid] = dict(label=source.label,published=source.published,url=source.url)
                    hosts.add(urlsplit(source.url).hostname)
                    refs.append(sid)
                cid = f'review_{section}_{n}'
                packet['claims'][cid] = {'info': claim.title + '. ' + claim.text, 'class': KINDS[claim.kind],
                                         'period': claim.period, 'source': refs}
                wanted.append(cid)
            narrative = 'review_' + section
            refs = list(dict.fromkeys(ref for key in wanted for ref in packet['claims'][key]['source']))
            intro = {'info': prepared.title + '. ' + prepared.lead, 'class': 'Lectura documentada',
                     'period': 'Consulta al ' + cutoff.isoformat(), 'source': refs}
            packet['claims'][narrative] = intro
            followup = narrative + '_signal'
            crossed_gap = prepared.gap
            covered = {'industria': {'nd_competencia'}, 'riesgos': {'nd_riesgo'}}.get(section, set())
            if section == 'contexto' and 'external_consensus_nd' in section_data['required']:
                crossed_gap = ''  # Retain the existing detailed N/D disclaimer once.
            for key in ('required','allowed'):
                section_data[key] = [cid for cid in section_data[key] if cid not in covered]
            watch = 'Qué seguir: ' + prepared.watch + (' ' + crossed_gap if crossed_gap else '')
            packet['claims'][followup] = {'info': watch, 'class': 'Interpretación y qué seguir',
                                          'period': 'Consulta al ' + cutoff.isoformat(), 'source': refs}
            added = [narrative,*wanted,followup]
        else:
            result = card(cik, view, cutoff)
            if not result:
                continue
            title, evidence, interpretation, period, refs = result
            for sid, (label, published, url) in refs.items():
                packet['sources'][sid] = dict(label=label, published=published, url=url)
                hosts.add(urlsplit(url).hostname)
            narrative = 'review_' + section
            packet['claims'][narrative] = {'info': title + '. ' + evidence, 'class': 'Lectura documentada', 'period': period, 'source': list(refs)}
            followup = narrative + '_signal'
            packet['claims'][followup] = {'info': interpretation, 'class': 'Interpretación y qué seguir', 'period': period, 'source': list(refs)}
            added = [narrative,followup]
        section_data['required'][:0] = added
        section_data['allowed'][:0] = added
    packet['sourceHosts'] = sorted(hosts)
    return packet


def render_overview(profile, section, cutoff):
    cik = int(profile['cik'])
    if cik not in DOSSIER:
        return
    detailed = reviewed_reading(cik, section, cutoff)
    result = card(cik, section, cutoff)
    with st.container(border=True, key='mn_review'):
        st.caption(f'ANÁLISIS PREPARADO · Corte de consulta {cutoff:%d/%m/%Y} · Fuentes fechadas')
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
