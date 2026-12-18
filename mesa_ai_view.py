"""Optional Groq browser-only component for the native company desk."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st

from groq_byok_view import enabled, markup

from mesa_ai_evidence import build_packet
from mesa_ai_filing_sections import parse_filing_sections
from mesa_sec_native import _download,annual_series,company_facts

MODES={'business':'Modelo de negocio','financial':'Evolución financiera','risk':'Riesgos','recent':'Contexto reciente','report':'Informe de inversión','definitions':'Explicaciones de la ficha'}


@st.cache_data(show_spinner=False,ttl=6*3600,max_entries=48)
def _public_excerpts(cik,filing):
    return _download(filing['url'],lambda raw:parse_filing_sections(raw,url=filing['url'],cik=cik,accession=filing['accession'],form=filing['form']),
                     limit=8_000_000,allow_primary_document=True)



def render_desk_ai(profile, mode, *, series=None, cutoff:date|None=None):
    if mode not in MODES:return
    # Rollout gate. It is unrelated to the previous server-side report setting.
    if not enabled():return
    cut=cutoff or datetime.now(ZoneInfo('America/New_York')).date()
    label='Usar IA con mi clave Groq'
    with st.expander('IA opcional · '+MODES[mode]):
        st.caption('La ficha, los datos publicados y el informe manual se mantienen. Sin clave no se llama a la IA.')
        if not st.checkbox(label,key='desk_ai_'+str(profile['cik'])+'_'+mode):return
        years=series if series is not None else []
        filings=[f for f in profile.get('annual',[]) if f.get('filed','')<=cut.isoformat()][:10]
        if series is None and mode in {'report','financial'} and filings:
            try:years=annual_series(profile['cik'],filings)
            except ValueError:years=[]
        refs={}; raw=None
        if mode in {'business','risk','report'} and filings:
            try:refs=_public_excerpts(profile['cik'],filings[0])
            except ValueError:pass
        if mode=='report' and years:
            try:raw=company_facts(profile['cik'])
            except ValueError:pass
        try:
            packet=build_packet(profile,years,raw,refs,cutoff=cut,mode=mode)
            prepared=markup(packet,mode,MODES[mode])
        except (ValueError,KeyError,TypeError,ArithmeticError):
            st.warning('No se pudo preparar evidencia comprobada. La información de la Mesa sigue disponible.');return
        st.iframe(prepared,height=720,alt='Copiloto de inversión '+MODES[mode])
