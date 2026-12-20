"""Optional public and BYOK Groq access for the native company desk."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo
from secrets import token_hex

import streamlit as st

from groq_byok_view import (
    GROQ_BETA_QUOTA_NOTICE, GROQ_DATA_POLICY, GROQ_PUBLIC_EVIDENCE_NOTICE, enabled, markup,
)

from mesa_ai_evidence import build_packet
from mesa_ai_external import MISSING, PILOT, pilot_records
from mesa_dossier_view import report_with_review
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


def render_desk_ai(profile, mode, *, series=None, cutoff:date|None=None, own_only=False):
    if mode not in MODES:return
    byok = enabled()
    settings = None if own_only else streamlit_settings()
    if not byok and settings is None:return
    cut=cutoff or datetime.now(ZoneInfo('America/New_York')).date()
    slot='desk_ai_'+str(profile['cik'])+'_'+mode
    with st.expander(('IA con clave propia · ' if own_only else 'IA opcional · ')+MODES[mode]):
        if own_only:
            st.caption('Opcional. El análisis preparado no necesita clave ni consultas. Esta herramienta solo sirve para seleccionar otras referencias del paquete con tu propia clave.')
        elif settings is None:
            st.caption('La ficha, los datos publicados y el informe manual se mantienen. Sin clave no se llama a la IA.')
        else:
            st.caption('Beta pública gratuita. Al generar confirmas que tienes al menos 18 años. Límite compartido: 30 consultas al día (UTC), hasta 3 por sesión. Uso informativo, no asesoramiento de inversión.')
        own = byok and st.checkbox('Usar IA con mi clave Groq',key=slot)
        submit = False
        state_key = slot+'_public_result'
        if not own and settings is not None:
            st.caption(GROQ_PUBLIC_EVIDENCE_NOTICE)
            st.caption(GROQ_BETA_QUOTA_NOTICE)
            st.caption(f'[Política de datos de Groq]({GROQ_DATA_POLICY})')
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


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=24)
def _prepared_markup(packet):
    # Full packet (issuer, cut, evidence and section definitions) is part of the cache key.
    sections=packet['modes']['report']
    selection={name: list(spec['required']) for name,spec in sections.items()}
    for name, parents in {'rentabilidad': ('movement',), 'beneficios': ('caja_1','resultados_1'),
                           'asignacion': ('caja_1',), 'vigilar': ('curated_risk',)}.items():
        selection[name].extend(key for key in parents if key in sections[name]['allowed'] and key not in selection[name])
    return markup(packet,'report','Informe de inversión preparado',public_selection=selection)


def render_prepared_report(profile, cutoff):
    st.subheader('Informe de inversión preparado')
    st.caption('Sin clave ni gasto de cuota de IA al abrirlo. Lectura revisada y cuentas SEC, separadas del simulador manual. Los datos no verificables figuran como N/D.')
    filings=[f for f in profile.get('annual',[]) if f.get('filed','')<=cutoff.isoformat()][:10]
    rows=[]; raw=None
    if filings:
        try:
            rows=annual_series(profile['cik'],filings)
            if rows:
                raw=company_facts(profile['cik'])
        except ValueError:
            pass
    try:
        packet=build_packet(profile,rows,raw,cutoff=cutoff,mode='report')
        report_with_review(packet,profile['cik'],cutoff)
        st.iframe(_prepared_markup(packet),height=700,alt='Informe de inversión preparado')
    except (ValueError,KeyError,TypeError,ArithmeticError):
        st.warning('N/D: no se pudo preparar el informe al corte mostrado. El simulador y las fuentes originales siguen disponibles.')
