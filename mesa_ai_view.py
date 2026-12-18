"""Optional public and BYOK Groq access for the native company desk."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo
from secrets import token_hex

import streamlit as st

from groq_byok_view import enabled, markup

from mesa_ai_evidence import build_packet
from mesa_ai_external import MISSING, PILOT, pilot_records
from mesa_groq_public import generate, PublicUnavailable, streamlit_settings
from mesa_ai_filing_sections import parse_filing_sections
from mesa_sec_native import _download,annual_series,company_facts

MODES={'business':'Modelo de negocio','financial':'Evolución financiera','risk':'Riesgos','recent':'Contexto reciente','report':'Informe de inversión','definitions':'Explicaciones de la ficha'}


@st.cache_data(show_spinner=False,ttl=6*3600,max_entries=48)
def _public_excerpts(cik,filing):
    return _download(filing['url'],lambda raw:parse_filing_sections(raw,url=filing['url'],cik=cik,accession=filing['accession'],form=filing['form']),
                     limit=8_000_000,allow_primary_document=True)



def render_external_context(profile):
    cik=int(profile['cik'])
    if cik not in PILOT:return
    cut=datetime.now(ZoneInfo('America/New_York')).date()
    records=list(pilot_records(cik,cut))
    st.subheader('Noticias y análisis con fuente')
    st.caption('Piloto de referencias revisadas para Apple y Ferrari; no es un canal de noticias en tiempo real. Distingue datos publicados, guía de la dirección y análisis de terceros.')
    for _,category,period,text,refs in records:
        st.markdown('**'+category+'**')
        st.caption(period)
        st.write(text)
        for ref in refs.values():
            st.link_button(ref['label']+' · '+ref['published'],ref['url'],icon=':material/open_in_new:')
    if not records:
        st.info('No hay fuentes externas verificadas dentro de la ventana del piloto al corte de la ficha.')
    st.caption(MISSING)


def render_desk_ai(profile, mode, *, series=None, cutoff:date|None=None):
    if mode not in MODES:return
    byok = enabled()
    settings = streamlit_settings()
    if not byok and settings is None:return
    cut=cutoff or datetime.now(ZoneInfo('America/New_York')).date()
    slot='desk_ai_'+str(profile['cik'])+'_'+mode
    with st.expander('IA opcional · '+MODES[mode]):
        if settings is None:
            st.caption('La ficha, los datos publicados y el informe manual se mantienen. Sin clave no se llama a la IA.')
        else:
            st.caption('Beta pública gratuita. Al generar confirmas que tienes al menos 18 años. Solo se envían referencias públicas a Groq. No se envían datos de tu valoración. Límite compartido: 30 consultas al día (UTC), hasta 3 por sesión. Uso informativo, no asesoramiento de inversión.')
        own = byok and st.checkbox('Usar IA con mi clave Groq',key=slot)
        submit = False
        state_key = slot+'_public_result'
        if not own and settings is not None:
            action='Generar informe sin clave' if mode=='report' else 'Completar esta sección sin clave'
            submit=st.button(action,key=slot+'_submit')
        existing=st.session_state.get(state_key)
        if not (own or submit or (settings is not None and existing and existing[0]==cut)):
            return
        if not own and not submit:
            st.iframe(existing[1],height=720,alt='Copiloto de inversión '+MODES[mode])
            return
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
            if own:
                prepared=markup(packet,mode,MODES[mode])
            else:
                st.session_state.pop(state_key,None)
                session=st.session_state.setdefault('mesa_groq_public_session',token_hex(16))
                with st.spinner('Consultando a Groq con fuentes públicas…'):
                    prepared=markup(packet,mode,MODES[mode],public_selection=generate(settings,packet,mode,session))
                st.session_state[state_key]=(cut,prepared)
        except PublicUnavailable as exc:
            st.warning({
                'daily_limit':'Se agotó la cuota pública de hoy. Se renueva a las 00:00 UTC. La Mesa y el acceso con tu clave siguen disponibles.',
                'session_limit':'Esta sesión alcanzó su límite de 3 consultas públicas. Puedes usar tu clave Groq o continuar sin IA.',
                'provider_limit':'Groq alcanzó su límite de uso. Prueba más tarde. Los datos y el informe manual siguen disponibles.',
                'busy':'La beta pública está ocupada. Prueba en un momento o usa tu clave Groq.',
            }.get(str(exc),'La IA pública no está disponible ahora. Los datos y el informe manual siguen disponibles.'));return
        except (ValueError,KeyError,TypeError,ArithmeticError):
            st.warning('No se pudo preparar evidencia comprobada. La información de la Mesa sigue disponible.');return
        st.iframe(prepared,height=720,alt='Copiloto de inversión '+MODES[mode])
