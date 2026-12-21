"""Native Streamlit company desk. Market embeds never receive app data or feed valuation."""
from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from market_quotes import _TICKER, _embed, _isolated, _widget
from mercado_inicio import render_market_home
from mesa_business_lines import BUSINESS_LINES, render_business_lines
from mesa_comparables import render_comparables
from mesa_ai_evidence import PANEL_MODES
from mesa_ai_view import render_desk_ai, render_external_context, render_prepared_report
from mesa_basic_ratios_view import render_basic_ratios
from mesa_dossier import DOSSIER
from mesa_market_stats_view import render_key_statistics
from mesa_research import reading as reviewed_reading
from mesa_dossier_view import current_cutoff, render_overview
from finance_ai_help import render_finance_help
from mesa_quarterly import KINDS as STATEMENT_KINDS, duration_caption, quarter_choices
from mesa_scenario import render_scenario
from mesa_watchlist import render_watchlist, watch_button
from mesa_sec_native import ANNUAL_DOCS, SEC, annual_series, company, finite, issuer_directory, rate, statement_index, statement_table

_ROUTES = ('Portada','Empresa','Mercados','Seguimiento','Herramientas de análisis')
_SECTIONS = ('Resumen','Modelo de negocio',BUSINESS_LINES,'Evolución financiera','Estados contables','Calidad del negocio','Comparables','Riesgos','Contexto reciente','Documentos','Escenarios e informe')
_QUICK = ('RACE','AAPL','MSFT','NVDA','GOOGL','AMZN')
_MKT = {'Nasdaq':'NASDAQ','NYSE':'NYSE','NYSE American':'AMEX'}
_BLUE = '#2955a1'
_INK = '#142942'
_GREEN = '#078353'
_GOLD = '#a26405'
_PURPLE = '#6351a6'
_FMT = lambda n,d=1: f'{n:,.{d}f}'.replace(',','\0').replace('.',',').replace('\0','.')


def _header():
    st.html(Path(__file__).with_name('mesa_native.css'))
    st.html('<div class="mn-top"><span class="mn-monogram" aria-hidden="true">01</span><div>'
            '<p class="mn-label">INVESTIGACIÓN DE EMPRESAS</p><h1>Mesa de análisis</h1>'
            '<p>Explora el negocio, los resultados y las publicaciones de cada empresa.</p></div><span class="mn-pill">SEC EDGAR · Cuentas oficiales</span></div>')


def _issuer_select():
    rows = issuer_directory()
    by_ticker = {x['ticker']:x for x in rows}
    choices = sorted(rows,key=lambda x:(x['ticker'] not in _QUICK,_QUICK.index(x['ticker']) if x['ticker'] in _QUICK else x['ticker']))
    label = {r['ticker']: r['ticker']+' · '+r['title'] for r in choices}
    if 'mn_selected' not in st.session_state and st.session_state.get('mn_active_ticker') in by_ticker:
        st.session_state['mn_selected']=st.session_state['mn_active_ticker']
    with st.container(key='mn_search'):
        left,right = st.columns([4,1],vertical_alignment='bottom')
        with left:
            st.selectbox('Buscar empresa por nombre o ticker', list(label), index=None, key='mn_selected', format_func=label.get,
                         placeholder='Ej.: Ferrari, Apple, MSFT…')
        with right:
            st.caption('Empresas con ticker en el directorio SEC')
    return by_ticker.get(st.session_state.get('mn_selected')), by_ticker


def _company_header(issuer, profile):
    ticker=issuer['ticker']
    title=(profile or {}).get('name') or issuer['title']
    filings=(profile or {}).get('annual',[])
    recent = f'Cierre anual · {filings[0]["end"]}' if filings else 'Cuentas publicadas · SEC EDGAR'
    info = ' · '.join(str(x) for x in (ticker, issuer['exchange'], (profile or {}).get('sic')) if x)
    s=escape
    st.html(f'<div class="mn-company"><span class="mn-badge" aria-hidden="true">{s(ticker[:5])}</span>'
            f'<div><p class="mn-label">FICHA DE EMPRESA</p><h2>{s(title)}</h2><p>{s(info)}</p></div>'
            f'<span class="mn-cutoff">{s(recent)}</span></div>')


def _filing_link(label, filing):
    st.link_button(label, filing['url'], icon=':material/open_in_new:')


def _safe_cell(text):
    return '<br>'.join(escape(piece) for piece in text.split('\n'))


def _literal_html(title, rows):
    body=[]
    for row in rows:
        cells=[]
        for i,(text,kind,col,span) in enumerate(row):
            kind = 'th' if kind=='th' or i==0 else 'td'
            scope = (' scope="row"' if i==0 else ' scope="col"') if kind=='th' else ''
            cells.append(f'<{kind}{scope} colspan="{int(col)}" rowspan="{int(span)}">{_safe_cell(text)}</{kind}>')
        body.append('<tr>'+''.join(cells)+'</tr>')
    return ('<div class="mn-table-wrap" tabindex="0" role="region" aria-label="'+escape(title,quote=True)+'">'
            '<table class="mn-literal"><caption>'+escape(title)+'</caption><tbody>'+''.join(body)+'</tbody></table></div>')


def _states(profile):
    st.subheader('Estados financieros publicados')
    st.caption('Las tablas reproducen rótulos, importes, signos, unidades y columnas del informe de EDGAR. Los informes y sus encabezados pueden estar en inglés.')
    mode = st.segmented_control('Periodicidad de los estados contables', ('Anual','Trimestral'),
                                default='Anual', required=True, key='mn_statement_mode')
    if mode == 'Trimestral':
        _quarterly_states(profile)
        return
    annual = profile['annual'][:10]
    if not annual:
        render_basic_ratios(profile, [], 'statements')
        st.info('La SEC no devolvió un informe anual 10-K, 20-F o 40-F para este emisor. Consulta el expediente oficial.')
        st.link_button('Abrir expediente SEC',f'{SEC}/edgar/browse/?CIK={int(profile["cik"])}');return
    amended = {x['end']:x for x in profile['documents'] if x['form'].endswith('/A') and x['form'] in ANNUAL_DOCS}
    c1,c2 = st.columns([1,2])
    by_date={x['end']:x for x in annual}
    with c1:
        end = st.selectbox('Cierre fiscal',list(by_date),format_func=lambda e:e+' · '+by_date[e]['form'],key='mn_year_'+profile['cik'])
    with c2:
        kind=st.radio('Estado financiero',('Resultados','Balance','Flujos de caja'),horizontal=True,key='mn_statement')
    f=by_date[end]
    render_basic_ratios(profile, _series(profile), 'statements', filing=f)
    source_a,source_b=st.columns([1,1])
    with source_a:
        _filing_link('Informe anual completo · '+f['form'],f)
    with source_b:
        if end in amended:
            _filing_link('Enmienda publicada · '+amended[end]['form'],amended[end])
    _published_table(f, kind, profile['cik'])


def _quarterly_states(profile):
    st.caption('Resultados del trimestre si están publicados; balance al cierre; flujos por el periodo que indica la fuente, a menudo acumulados desde el inicio del ejercicio.')
    by_date = quarter_choices(profile['cik'], profile.get('quarterly', ()))
    if not by_date:
        st.info('No hay estados intermedios compatibles verificados para esta empresa. Consulta las publicaciones del emisor en EDGAR.')
        st.link_button('Abrir expediente SEC',f'{SEC}/edgar/browse/?CIK={int(profile["cik"])}')
        return
    c1,c2 = st.columns([1,2])
    with c1:
        end = st.selectbox('Cierre trimestral o intermedio',list(by_date),format_func=lambda e:e+' · '+by_date[e]['form'],
                           key='mn_quarter_'+profile['cik'])
    with c2:
        kind = st.radio('Estado financiero',STATEMENT_KINDS,horizontal=True,key='mn_statement_quarter')
    f=by_date[end]
    s1,s2=st.columns(2)
    with s1:
        _filing_link('Informe trimestral completo · '+f['form'],f)
    with s2:
        if f.get('amendment'):
            _filing_link('Enmienda publicada · 10-Q/A',f['amendment'])
    if 'periods' in f:
        st.info(f'{kind}: {f["periods"][kind]}. Consulta la tabla original en el anexo enlazado. En esta ficha no se ha reproducido esa tabla.')
        return
    _published_table(f,kind,profile['cik'],quarterly=True)


def _published_table(f, kind, cik, *, quarterly=False):
    try:
        with st.spinner('Abriendo el índice del informe SEC…'):
            reports=statement_index(f['root'])[kind]
        if not reports:
            st.info('El visor no encontró esa tabla en el índice de EDGAR. Consulta el informe trimestral enlazado; no se ha sustituido ninguna cifra.' if quarterly else 'El visor no encontró esa tabla en el índice de EDGAR. El informe anual enlazado arriba contiene los estados publicados; no se ha sustituido ninguna cifra.'); return
        if len(reports)>1:
            match={name:file for name,file in reports}
            title=st.selectbox('Tabla publicada por la empresa',list(match),key='mn_filing_choice_'+cik+f['end']+kind+('quarter' if quarterly else ''))
            sheet=match[title]
        else:
            title,sheet=reports[0]
        with st.spinner('Leyendo la tabla original de la SEC…'):
            table=statement_table(f['root'],sheet)
        if quarterly:
            st.caption(duration_caption(kind, table))
        st.html(_literal_html(title,table))
        st.link_button('Abrir esta misma tabla en EDGAR',f['root']+sheet,icon=':material/open_in_new:')
    except ValueError:
        st.warning(f'La tabla de EDGAR no respondió o no tiene un formato que pueda reproducir. Usa el informe {"trimestral" if quarterly else "anual"} completo enlazado arriba. Las cifras no se han reconstruido.')


def _describe(profile):
    if profile.get('sic'):
        st.markdown('**Actividad registrada en la SEC**')
        st.write(profile['sic'])
    if profile.get('location'):
        st.markdown('**Dirección empresarial registrada**')
        st.write(profile['location'])
    st.markdown('**Identificador SEC (CIK)**')
    st.write(str(int(profile['cik'])))


def _quote(issuer):
    ex=_MKT.get(issuer['exchange'])
    if not ex:
        st.info('Sin bolsa estadounidense identificada: no se muestra la cotización de un ticker ambiguo.');return
    st.iframe(_isolated(_widget(ex,issuer['ticker']),'Cotización oficial de TradingView',allow_popups=True),height=339,alt='Cotización oficial de TradingView')
    st.caption('TradingView · Puede llevar retraso. El widget no alimenta el DCF ni las cuentas de la SEC.')


def _tradingview_fundamentals(exchange, ticker, *, compact=False):
    # Use only the listing identified by the SEC directory. Never guess the exchange.
    if exchange not in _MKT.values() or not _TICKER.fullmatch(ticker):
        raise ValueError('Mercado o ticker no compatible.')
    target = f'https://www.tradingview.com/symbols/{exchange}-{ticker}/'
    config = {'symbol': f'{exchange}:{ticker}', 'width': '100%', 'height': '100%',
              'autosize': True, 'locale': 'es', 'colorTheme': 'light',
              'isTransparent': False, 'displayMode': 'compact' if compact else 'regular', 'largeChartUrl': ''}
    title = f'Fundamentales de TradingView · {ticker}'
    return _isolated(_embed('financials', config, f'Fundamentales de {ticker}', target),
                     title, allow_popups=True), target


_STATS_LAYOUT = """<style>
.st-key-mn_summary_stats [data-testid=stHorizontalBlock]:has(> [data-testid=stColumn] .st-key-mn_market_stats){container-type:inline-size}
.st-key-mn_summary_stats .st-key-mn_market_stats{container-type:inline-size}
.st-key-mn_summary_stats .st-key-mn_market_stats .mn-market-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
@container (max-width:570px){.st-key-mn_summary_stats .st-key-mn_market_stats .mn-market-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container (max-width:385px){.st-key-mn_summary_stats .st-key-mn_market_stats .mn-market-grid{grid-template-columns:minmax(0,1fr)}}
@container (max-width:900px){.st-key-mn_summary_stats [data-testid=stHorizontalBlock]:has(> [data-testid=stColumn] .st-key-mn_market_stats)>[data-testid=stColumn]{flex:1 1 100%;min-width:0}}
</style>"""


def _summary_statistics(issuer, profile, series):
    exchange, ticker = _MKT.get(issuer['exchange']), issuer['ticker']
    if not exchange or not _TICKER.fullmatch(ticker):
        render_key_statistics(issuer, profile, series)
        return
    # This only picks the starting state. Both views keep the native toggle.
    agent = st.context.headers.get('User-Agent', '').lower()
    handheld = any(token in agent for token in ('iphone', 'ipod', 'android', 'mobile'))
    with st.container(key='mn_summary_stats'):
        st.html(_STATS_LAYOUT)
        stats, vendor = st.columns([1, 1.1], gap='medium')
        with stats:
            render_key_statistics(issuer, profile, series)
        with vendor:
            panel = st.expander('Fundamentales de TradingView', expanded=not handheld,
                                key='mn_tv_fundamentals', on_change='rerun')
            with panel:
                if panel.open:
                    markup, link = _tradingview_fundamentals(exchange, ticker, compact=handheld)
                    st.caption('Solo consulta. Los datos de TradingView no se importan ni se usan en los ratios del Valorador o en el DCF.')
                    if handheld:
                        st.caption('Desliza el panel hacia los lados para ver Valoración y las demás columnas.')
                    st.iframe(markup, height=510 if handheld else 590, alt=f'Fundamentales de TradingView · {ticker}')
                    st.caption('La cobertura depende del símbolo.')
                    st.link_button('Abrir en TradingView', link, icon=':material/open_in_new:')


def _doc_list(profile,limit=12):
    if not profile['documents']:
        st.info('No hay documentos recientes en este expediente SEC.');return
    for item in profile['documents'][:limit]:
        a,b=st.columns([1.3,1])
        with a:
            _filing_link(item['form']+' · '+item['filed'],item)
        with b:
            st.caption(('Cierre '+item['end']) if item.get('end') else 'Presentación SEC')


def _series(profile):
    if not profile['annual']:
        return []
    try:
        with st.spinner('Buscando cifras anuales comparables en EDGAR…'):
            return annual_series(profile['cik'],profile['annual'])
    except ValueError:
        return []


def _figure(years, keys, *, margin=False, bars=False, height=250):
    fig=go.Figure()
    for i,(key,label,color) in enumerate(keys):
        x, y, notes = [], [], []
        old = None
        for row in reversed(years):
            v=row.get(key)
            basis=(row.get('basis',{}).get(key),row.get('currency'),row.get('taxonomy'))
            if old is not None and old != basis and not bars:
                # No connecting line through a change in currency, definition, or a missing filing/fact.
                x.append(row['end']); y.append(None); notes.append('')
            x.append(row['end']); y.append(v if margin else v/1e6 if finite(v) else None); notes.append(row.get('currency') or '')
            old = basis
        if not any(finite(v) for v in y):
            continue
        hover='%{x}<br>%{y:.2f} %<extra></extra>' if margin else '%{x}<br>%{y:,.1f} M %{customdata}<extra></extra>'
        common=dict(x=x,y=y,name=label,customdata=notes,hovertemplate=hover)
        if bars:
            fig.add_bar(**common,marker_color=color)
        else:
            fig.add_scatter(**common,line={'color':color,'width':2.4},mode='lines+markers',marker={'size':6},connectgaps=False)
    if not fig.data:
        return None
    currencies={r['currency'] for r in years if r.get('currency')}
    if len(currencies)>1 and not margin:
        return None
    units='%' if margin else 'M '+next(iter(currencies),'')
    fig.update_layout(height=height,margin=dict(l=8,r=12,t=13,b=15),plot_bgcolor='#ffffff',paper_bgcolor='rgba(0,0,0,0)',
                      font=dict(color=_INK,size=12),legend=dict(orientation='h',y=-.25),showlegend=len(fig.data)>1,
                      separators=',.',xaxis=dict(type='category',tickangle=-35 if len(years)>6 else 0),
                      yaxis=dict(title=units,gridcolor='#e7edf4',zerolinecolor='#c3cfdc',tickformat=',.0f' if not margin else '.0f'))
    return fig


def _sparkline(years, key):
    latest=years[0]
    series=[]
    for point in reversed(years[:6]):
        v=point.get(key)
        compatible=(point.get('currency')==latest.get('currency') and point.get('basis',{}).get(key)==latest.get('basis',{}).get(key))
        series.append(v if compatible and finite(v) else None)
    if len(series)<2 or any(v is None for v in series):
        return ''
    lo,hi=min(series),max(series)
    coords=' '.join(f'{8+i*106/(len(series)-1):.1f},{26-(v-lo)/(hi-lo or 1)*20:.1f}' for i,v in enumerate(series))
    clr='#0a7855' if series[-1]>=series[0] else '#b14442'
    return (f'<div class="mn-spark" aria-hidden="true"><svg viewBox="0 0 122 32" focusable="false">'
            f'<path d="M 8 26 H 114" stroke="#d9e4ee" fill="none"/><polyline points="{coords}" fill="none" stroke="{clr}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/></svg></div>')


def _cards(years, items, *, cagr=False):
    if not years:
        return
    current=years[0]
    columns=st.columns(len(items))
    for col,(key,label) in zip(columns,items):
        with col, st.container(border=True):
            v=current.get(key)
            if not finite(v):
                st.metric(label,'Sin serie');continue
            delta=rate(years,key,10 if cagr else 1) if not key.endswith('_margin') else None
            text=_FMT(v)+' %' if key.endswith('_margin') else _FMT(v/1e6)+' M '+current['currency']
            st.metric(label,text,delta=(_FMT(delta)+' % '+('CAGR 10 a' if cagr else 'interanual')) if delta is not None else None)
            if not cagr and (spark:=_sparkline(years,key)):
                st.html(spark)


def _financial(profile):
    st.subheader('Evolución financiera')
    st.caption('Ejercicios cerrados · hasta 10 observaciones · en moneda de la publicación, sin conversión')
    series=_series(profile)
    render_basic_ratios(profile, series, 'financial')
    if not series or not any(r.get('basis') for r in series):
        st.info('No hay una serie comparable de Company Facts para este emisor. Consulta el estado literal en «Estados contables».');return
    _cards(series,(('revenue','Ingresos'),('ebitda','EBITDA calculado'),('net','Beneficio neto'),('fcf','Flujo de caja libre')),cagr=True)
    specs=[('Ingresos',[('revenue','Ingresos',_BLUE)],False,True),
           ('EBITDA y beneficio',[('ebitda','EBITDA calculado',_BLUE),('net','Beneficio neto',_GREEN)],False,True),
           ('Márgenes',[('gross_margin','Bruto',_GREEN),('operating_margin','Operativo',_BLUE),('ebitda_margin','EBITDA',_PURPLE),('net_margin','Neto',_GOLD)],True,False),
           ('Caja y reinversión',[('operating_cash','Flujo operativo',_BLUE),('fcf','Flujo libre',_GREEN),('capex','Compras de inmovilizado',_GOLD)],False,True),
           ('Deuda y efectivo',[('debt','Deuda total etiquetada',_BLUE),('cash','Efectivo',_GREEN)],False,False)]
    for start in range(0,len(specs),2):
        for col,(label,metrics,margin,bars) in zip(st.columns(2),specs[start:start+2]):
            with col,st.container(border=True):
                st.markdown('**'+label+'**')
                fig=_figure(series[:10],metrics,margin=margin,bars=bars)
                if fig:
                    st.plotly_chart(fig,config={'displayModeBar':False},key='mn_'+label)
                else:
                    st.caption('No hay una serie homogénea de Company Facts para este gráfico. Consulta los estados literales.')
    with st.expander('Ver cifras comparables y definiciones'):
        selected=(('revenue','Ingresos'),('gross','Beneficio bruto'),('operating','Resultado operativo'),('ebitda','EBITDA calculado'),('net','Beneficio neto'),('assets','Activos'),('liabilities','Pasivos'),('equity','Patrimonio'),('cash','Efectivo'),('debt','Deuda total etiquetada'),('operating_cash','Flujo operativo'),('capex','Compras de inmovilizado'),('fcf','Flujo libre'))
        st.dataframe(pd.DataFrame({r['end']+' · '+(r['currency'] or 'moneda s/d'):[_FMT(r[k]/1e6) if finite(r.get(k)) else None for k,_ in selected] for r in series[:10]},index=[label for _,label in selected]),width='stretch')
        st.caption('Importes en millones. EBITDA calculado = resultado operativo + depreciación/amortización de etiqueta conjunta. FCL = flujo operativo − compras de inmovilizado. Beneficio bruto publicado o ingresos menos coste de ventas, si ambos están identificados. Margen neto consolidado o, si falta, atribuible a la dominante. CAGR solo con diez intervalos, misma etiqueta, moneda, taxonomía y cierres consecutivos.')


def _summary(issuer,profile):
    series=_series(profile)
    render_basic_ratios(profile, series, 'summary')
    if series and any(r.get('basis') for r in series):
        st.caption('Métricas del último ejercicio publicado en EDGAR, no LTM ni estimaciones.')
        _cards(series,(('revenue','Ingresos'),('operating','Resultado operativo'),('net','Beneficio neto'),('fcf','Flujo libre')))
    c1,c2=st.columns([1.62,1],gap='medium')
    with c1,st.container(border=True):
        st.markdown('**COTIZACIÓN**');_quote(issuer)
    with c2,st.container(border=True):
        st.markdown('**INFORMACIÓN CLAVE**');_describe(profile)
        if profile['annual']:
            st.caption('Última cuenta anual seleccionable')
            _filing_link(profile['annual'][0]['form']+' · '+profile['annual'][0]['end'],profile['annual'][0])
    _summary_statistics(issuer, profile, series)
    st.subheader('Publicaciones SEC recientes')
    _doc_list(profile,4)


def _linked_sections(section,profile):
    st.subheader(section)
    f=profile['annual'][0] if profile['annual'] else None
    if section=='Modelo de negocio':
        _describe(profile)
        st.write('La descripción completa del negocio, actividades y segmentos está en «Business» (10-K) o «Information on the Company» (20-F).')
    elif section=='Riesgos':
        st.write('Consulta «Risk Factors» en el informe anual. Se enlaza al texto del emisor, no a una lista de riesgos inferidos.')
    elif section=='Calidad del negocio':
        st.write('Observa rentabilidad y conversión de caja por ejercicio. No se asigna una puntuación automática en esta vista.')
        series=_series(profile)
        render_basic_ratios(profile, series, 'quality')
        if series:
            fig=_figure(series[:10],[('gross_margin','Bruto',_GREEN),('operating_margin','Operativo',_BLUE),('fcf_margin','Flujo libre',_PURPLE)],margin=True)
            if fig: st.plotly_chart(fig,config={'displayModeBar':False},key='mn_quality')
    if f:
        _filing_link('Abrir informe anual en la SEC',f)


def _rail(route, issuer=None, section=None):
    def move(area=None, page=None):
        if area: st.session_state['mn_route']=area
        if page: st.session_state['mn_company_page']=page
    with st.sidebar,st.container(key='mn_rail'):
        st.html('<div class="mn-rail-title"><small>INVESTMENT COPILOT</small><strong>Mesa de análisis</strong></div>')
        if issuer:
            st.caption(str(issuer['ticker'])+' · Ficha de empresa')
            quick=(('Resumen','dashboard'),('Evolución financiera','show_chart'),('Estados contables','table_chart'),('Documentos','description'),('Escenarios e informe','functions'))
            for page,icon in quick:
                st.button(page,key='mn_rail_'+icon,icon=f':material/{icon}:',width='stretch',type='primary' if section==page else 'tertiary',on_click=move,args=('Empresa',page))
        else:
            st.caption('Investiga empresas y consulta los mercados.')
        st.divider()
        for area,icon in (('Portada','space_dashboard'),('Empresa','search'),('Mercados','public'),('Seguimiento','bookmark'),('Herramientas de análisis','tune')):
            st.button(area,key='mn_rail_'+icon,icon=f':material/{icon}:',width='stretch',type='primary' if route==area else 'tertiary',on_click=move,args=(area,))


def render_native_mesa(legacy, market_tools, report_tools):
    """Render only the active view; keep old full toolset reachable during migration."""
    with st.container(key='mn_shell'):
        if st.session_state.get('mn_route', 'Portada') == 'Portada':
            st.html(Path(__file__).with_name('mesa_native.css'))
        else:
            _header()
        route=st.segmented_control('Área de la Mesa',_ROUTES,default='Portada',required=True,key='mn_route',label_visibility='collapsed') or 'Portada'
        if route=='Portada':
            _rail(route)
            def quick_access():
                shortcuts=(('Buscar empresa','Empresa','search'),('Abrir mercados','Mercados','show_chart'),('Mi seguimiento','Seguimiento','bookmark'),('Herramientas','Herramientas de análisis','tune'))
                for col,(label,dest,icon) in zip(st.columns(4),shortcuts):
                    col.button(label,key='mn_home_'+icon,icon=f':material/{icon}:',width='stretch',type='primary' if dest=='Empresa' else 'secondary',on_click=lambda page=dest:st.session_state.update(mn_route=page))
            render_market_home(desk=True, quick_access=quick_access)
            return
        if route!='Empresa':
            _rail(route)
            if route=='Mercados':
                st.subheader('Mercados y contexto macro')
                st.caption('Conserva los gráficos y fuentes del panel de mercados, y la consulta de cotizaciones con clave propia.')
                market_tools()
                legacy(market='indices')
            elif route=='Seguimiento':
                render_watchlist({i['ticker']:i for i in issuer_directory()})
            else:
                st.subheader('Escenarios, comparables e informes')
                st.caption('Para el simulador y el informe nativos, selecciona una empresa en su ficha. La versión anterior conserva las demás herramientas mientras se comprueba su migración.')
                st.button('Ir a Escenarios e informe',key='mn_open_scenario',on_click=lambda:st.session_state.update(mn_route='Empresa',mn_company_page='Escenarios e informe'))
                report_tools()
                legacy(ticker=st.session_state.get('mn_active_ticker'))
            return
        issuer,directory=_issuer_select()
        if not issuer:
            st.session_state.pop('mn_active_ticker',None)
            _rail(route)
            with st.container(key='mn_entry'):
                st.markdown('### Elige una empresa para empezar')
                st.markdown('Accede a sus cuentas originales de la SEC, compara ejercicios y consulta su gráfico de cotización.')
                for col,ticker in zip(st.columns(3),('RACE','AAPL','MSFT')):
                    with col:
                        if ticker in directory:
                            st.button(directory[ticker]['title']+' · '+ticker,width='stretch',
                                      on_click=lambda t=ticker:st.session_state.update(mn_selected=t),key='mn_quick_'+ticker)
            return
        st.session_state['mn_active_ticker']=issuer['ticker']
        try:
            with st.spinner('Abriendo expediente de la SEC…'):
                profile=company(issuer['cik'])
        except ValueError:
            _rail(route,issuer)
            _company_header(issuer,None)
            st.warning('No se pudo abrir el expediente SEC ahora mismo. El enlace oficial sigue disponible.')
            st.link_button('Abrir expediente completo en la SEC',f'{SEC}/edgar/browse/?CIK={int(issuer["cik"])}')
            if st.button('Volver a consultar la SEC'): st.rerun()
            return
        _company_header(issuer,profile)
        section=st.segmented_control('Secciones de empresa',_SECTIONS,default='Resumen',required=True,key='mn_company_page',label_visibility='collapsed') or 'Resumen'
        _rail(route,issuer,section)
        prepared = int(profile['cik']) in DOSSIER
        cut = current_cutoff()
        if prepared and section != BUSINESS_LINES:
            render_overview(profile,section,cut)
        if section=='Resumen':
            watch_button(issuer)
            _summary(issuer,profile)
        elif section==BUSINESS_LINES:render_business_lines(profile['cik'])
        elif section=='Estados contables':_states(profile)
        elif section=='Evolución financiera':_financial(profile)
        elif section=='Escenarios e informe':
            if prepared:
                render_prepared_report(profile,cut)
            render_scenario(profile,issuer,_series)
        elif section=='Comparables':render_comparables(profile,issuer,directory,_series)
        elif section in ('Contexto reciente','Documentos'):
            st.subheader('Publicaciones recientes de la SEC' if section=='Contexto reciente' else 'Documentos y estados originales')
            if section=='Documentos':
                st.write('Todos los enlaces abren la publicación original. Para leer las tablas dentro de la ficha, abre «Estados contables».')
                st.link_button('Abrir expediente completo en la SEC',f'{SEC}/edgar/browse/?CIK={int(profile["cik"])}')
            _doc_list(profile,5 if section=='Contexto reciente' else 20)
            if section=='Contexto reciente':
                if reviewed_reading(profile['cik'],section,cut):
                    with st.expander('Más referencias de prensa y análisis'):
                        render_external_context(profile)
                else:
                    render_external_context(profile)
        else: _linked_sections(section,profile)
        if section in PANEL_MODES:
            render_desk_ai(profile,PANEL_MODES[section], own_only=prepared)
        if section in {'Evolución financiera','Comparables'}: render_finance_help('desk','mesa_ratios')
