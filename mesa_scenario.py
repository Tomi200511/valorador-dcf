"""Server supplies public SEC facts; the in-page scenario component stays local."""
from functools import lru_cache
from pathlib import Path

import streamlit as st

from mesa_scenario_data import projection_base
from mesa_sec_native import company_facts, detail_index, statement_table
from mesa_watchlist import watch_button


@lru_cache(maxsize=1)
def _renderer():
    path = Path(__file__)
    return st.components.v2.component('mesa-scenario-native', html='<div class="scenario-root"></div>',
                                     css=path.with_suffix('.css').read_text(encoding='utf-8'),
                                     js=path.with_suffix('.js').read_text(encoding='utf-8'))


def _appendix(filing, ticker):
    with st.expander('Añadir tablas oficiales al informe'):
        st.caption('Añade tablas publicadas sobre ingresos, segmentos, zonas o deuda desde el visor de EDGAR. No cambia la base ni las hipótesis.')
        enabled = st.checkbox('Consultar el detalle anual de EDGAR', key='mn_scenario_annex_enabled_'+ticker)
        if not enabled:
            return []
        try:
            with st.spinner('Consultando el índice anual…'):
                available = {name:title for title,name in detail_index(filing['root'])}
        except ValueError:
            st.warning('No se pudo leer el índice de notas del informe. Sigue disponible el documento anual enlazado.')
            return []
        if not available:
            st.info('El índice no identifica tablas de detalle compatibles. No se reconstruyen partidas.')
            return []
        st.caption('Selecciona hasta cuatro tablas. Para cambiar la selección, desmarca una de las anteriores.')
        picked = []
        for name,title in available.items():
            if st.checkbox(title, key='mn_scenario_annex_'+ticker+'_'+filing['accession']+'_'+name):
                picked.append(name)
        if len(picked)>4:
            st.warning('Solo se pueden añadir cuatro tablas al mismo informe. Desmarca alguna antes de exportar el anexo.')
            return []
        files = picked
        tables = []
        for name in files:
            try:
                rows = statement_table(filing['root'],name)
                # Export the whole table or explicitly omit it; never silently truncate it.
                if len(rows)>150 or sum(len(c[0]) for row in rows for c in row)>35_000:
                    raise ValueError('La tabla es demasiado larga para el anexo.')
                tables.append({'title':available[name],'rows':rows,'url':filing['root']+name})
            except ValueError:
                st.warning('La tabla '+name+' no se pudo incluir completa; se conserva el enlace original.')
                st.link_button('Abrir '+name+' en la SEC',filing['root']+name)
        return tables


def render_scenario(profile, issuer, get_series):
    st.subheader('Escenarios e informe')
    ticker = issuer['ticker']
    choices = ['Última base estructurada', 'Último ejercicio anual (base histórica)'] if profile['recent'] and profile['recent'][0]['form'] not in ('20-F','40-F') else ['Último ejercicio anual (base histórica)']
    choice = st.selectbox('Periodo base', choices, key='mn_scenario_base_'+profile['cik'])
    annual_only = choice.startswith('Último ejercicio')
    try:
        with st.spinner('Comprobando etiquetas y periodo en EDGAR…'):
            scenario = projection_base(company_facts(profile['cik']), profile, annual_only=annual_only)
    except ValueError:
        st.warning('No se pudieron leer las cifras estructuradas de EDGAR. Prueba de nuevo o abre las cuentas en Documentos.')
        return
    if latest := scenario.get('latest'):
        st.caption(('TTM calculado' if scenario['ttm'] else 'Ejercicio anual')+' · '+
                   f'{scenario.get("start", "N/D")} a {latest["end"]} · presentado {latest["filed"]} · '+scenario.get('taxonomy','N/D'))
        st.link_button('Ver cuentas de la base · '+latest['form'], latest['url'])
    if scenario.get('notes'):
        for note in scenario['notes']:
            st.caption(note)
    if scenario['fields']:
        with st.expander('Ver cifras y etiquetas de la base'):
            st.dataframe([{'Partida':v['label'],'Valor':v['value'] if v['value'] is not None else 'N/D','Unidad':v['unit'],'Etiqueta SEC':v['tag'] or 'N/D'}
                          for v in scenario['fields'].values()],hide_index=True,width='stretch')
    if scenario['errors']:
        for error in scenario['errors']:
            st.warning(error)
        st.caption('No se generan proyecciones con cifras ausentes, ambiguas o no conciliadas.')
        return
    watch_button(issuer, scenario['latest'])
    appendix = _appendix(scenario['annual'], ticker)
    history = get_series(profile)
    data = {'scenario':scenario, 'ticker':ticker, 'profile':{'cik':profile['cik'],'sic':profile['sic'],'docs':profile['documents'][:4]},'history':history[:5], 'appendix':appendix}
    _renderer()(key='mn_sim_'+ticker, data=data)
