"""Reviewed issuer disclosures for the public desk; no data fetch or AI at render time."""
from dataclasses import dataclass

import streamlit as st

BUSINESS_LINES = 'Líneas de negocio'


@dataclass(frozen=True)
class Evidence:
    text: str
    source: tuple[str, str]


@dataclass(frozen=True)
class Mix:
    title: str
    unit: str
    total: int
    rows: tuple[tuple[str, int], ...]
    source: tuple[str, str]
    scale: int = 1


@dataclass(frozen=True)
class Profile:
    period: str
    summary: Evidence
    mixes: tuple[Mix, ...]
    clients: tuple[Evidence, ...]
    agreements: tuple[Evidence, ...]
    gap: str = ''
    total_only: Evidence | None = None


_V = 'https://www.sec.gov/Archives/edgar/data/751365/000162828026024204/'
_A = 'https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/'
_M = 'https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/'
_F = 'https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/'
_V_ANNUAL = ('Virco · 10-K, actividad y riesgos', _V+'virc-20260131.htm')
_V_RESULTS = ('Virco · resultados del ejercicio, archivados en SEC', 'https://www.sec.gov/Archives/edgar/data/751365/000162828026024202/exhibit991q401312026pressr.htm')
_V_NOTES = ('Virco · nota contable y concentración', _V+'R11.htm')
_A_ANNUAL = ('Apple · 10-K, actividad y distribución', _A+'aapl-20260926.htm')
_M_SEGMENTS = ('Microsoft · 10-K, nota de segmentos', _M+'R28.htm')
_M_OPENAI = ('Microsoft · 10-Q al 30/09/2026, nota 1', 'https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm')
_F_ANNUAL = ('Ferrari · 20-F', _F+'race-20251231.htm')

PROFILES = {
    751365: Profile(
        'Ejercicio fiscal 2026 · cierre 31/01/2026',
        Evidence('Vende sobre todo mobiliario escolar: sillas, pupitres, mesas y almacenamiento. También ofrece entrega, instalación y gestión de proyectos. Declara un solo segmento.', _V_ANNUAL),
        (),
        (Evidence('Vende a centros educativos, administraciones, distribuidores y mayoristas. Ningún cliente superó el 10 % de las ventas netas del ejercicio. Tres clientes no identificados representaban aproximadamente el 14 %, 11 % y 10 % de las cuentas por cobrar al cierre: es concentración de cobros, no de ventas.', _V_NOTES),),
        (Evidence('Acuerdo nacional de compras: Virco es el proveedor exclusivo de mobiliario móvil para aulas bajo ese acuerdo. Aproximadamente el 65 % de las ventas del ejercicio se fijó con sus precios. Los distritos suelen tramitar sus propios pedidos y pagos: el 65 % no corresponde a un cliente. El 10-K sitúa la segunda prórroga hasta 2026; no se confirma una renovación posterior.', _V_ANNUAL),),
        'El 10-K no publica un desglose de ventas por línea de producto.',
        Evidence('Ventas netas consolidadas: 199,652 millones de USD en el ejercicio fiscal 2026.', _V_RESULTS),
    ),
    320193: Profile(
        'Ejercicio fiscal 2026 · cierre 26/09/2026',
        Evidence('Apple vende dispositivos y presta servicios como publicidad, soporte, nube, contenidos y pagos. El iPhone es su mayor categoría de ventas.', _A_ANNUAL),
        (Mix('Ventas por productos y servicios', 'USD', 478834,
             (('iPhone',254098),('Servicios',123301),('Mac',37929),('Wearables, hogar y accesorios',35577),('iPad',27929)),
             ('Apple · desglose de ventas', _A+'R40.htm')),
         Mix('Segmentos geográficos (las mismas ventas, no se suman)', 'USD', 478834,
             (('Américas',198083),('Europa',127604),('Gran China',82378),('Japón',30908),('Resto de Asia-Pacífico',39861)),
             ('Apple · segmentos geográficos', _A+'R77.htm'))),
        (Evidence('Apple combina venta directa con operadores móviles y otros distribuidores. El canal indirecto supuso aproximadamente el 60 % de las ventas del ejercicio. Es una cifra de canal, no de un cliente; el dato citado no identifica clientes individuales.', _A_ANNUAL),),
        (Evidence('Google y Apple anunciaron en enero de 2026 una colaboración plurianual: la próxima generación de modelos de Apple se basará en Gemini y tecnología de nube de Google. El anuncio no cuantifica el importe ni fija una fecha exacta de vencimiento.', ('Comunicado conjunto de Google y Apple', 'https://blog.google/company-news/inside-google/company-announcements/joint-statement-google-apple/')),),
    ),
    789019: Profile(
        'Ejercicio fiscal 2026 · cierre 30/06/2026',
        Evidence('Microsoft agrupa sus negocios en productividad (Microsoft 365, LinkedIn, Dynamics), nube (Azure y productos de servidor) e informática personal (Windows, dispositivos, videojuegos y publicidad en búsqueda).', _M_SEGMENTS),
        (Mix('Ingresos por segmento operativo', 'USD', 331839,
             (('Productividad y procesos empresariales',139996),('Nube inteligente',137791),('Informática personal',54052)), _M_SEGMENTS),),
        (Evidence('Contraparte identificada: Microsoft declaró 10.000 millones de USD de ingresos por acuerdos comerciales con OpenAI, incluidos pagos por reparto de ingresos, en los tres meses al 30/09/2026. Es un dato trimestral de parte vinculada, no un porcentaje del ejercicio fiscal 2026 ni un ranking anual de clientes.', _M_OPENAI),),
        (Evidence('Microsoft describe a OpenAI como socio estratégico a largo plazo. La nota trimestral identifica transacciones comerciales y reparto de ingresos; el importe de ingresos no es el valor total del acuerdo.', _M_OPENAI),),
    ),
    1648416: Profile(
        'Ejercicio 2025 · cierre 31/12/2025',
        Evidence('Ferrari obtiene la mayor parte de los ingresos de coches y repuestos. Publica por separado patrocinios, ingresos comerciales y de marca, y otros ingresos.', _F_ANNUAL),
        (Mix('Ingresos por categoría publicada', 'EUR', 7145768,
             (('Coches y repuestos',6005243),('Patrocinios, comercial y marca',819551),('Otros ingresos',320974)),
             ('Ferrari · desglose de ingresos netos', _F+'R83.htm'), scale=1000),),
        (Evidence('Ferrari distribuye sus coches a través de una red autorizada. A cierre de 2025 eran 181 concesionarios con 195 puntos de venta. Son datos del canal; esta ficha no dispone de nombres ni porcentajes verificados de clientes individuales.', ('Ferrari · red comercial, Form SD archivado en SEC','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000079/fnv2026coverformsd.htm')),),
        (Evidence('Ferrari y HP anunciaron en abril de 2024 un patrocinio principal plurianual para Scuderia Ferrari, con presencia en Fórmula 1 y otros programas. El anuncio no da un importe ni una fecha exacta de vencimiento.', ('Ferrari · anuncio del acuerdo con HP','https://www.ferrari.com/en-EN/corporate/articles/ferrari-and-hp-announce-a-title-partnership-corporate')),),
    ),
}


def _money(value, scale):
    return f'{value/scale:,.{3 if scale==1000 else 0}f}'.replace(',', '_').replace('.', ',').replace('_', '.')


def _share(value, total):
    return f'{100*value/total:.1f}'.replace('.', ',')+' %'


def _source(source):
    label, url = source
    st.markdown(f'Fuente: [{label}]({url})')


def _evidence(e):
    st.write(e.text)
    _source(e.source)


def _mix(m):
    st.caption(f'Importes en millones de {m.unit} · porcentaje sobre el total de este ejercicio')
    rows = [{'Línea':name, f'M {m.unit}':_money(n,m.scale), 'Peso':_share(n,m.total)} for name,n in m.rows]
    rows.append({'Línea':'Total', f'M {m.unit}':_money(m.total,m.scale), 'Peso':'100 %'})
    st.table(rows, border='horizontal', hide_index=True)
    _source(m.source)


def render_business_lines(cik):
    st.subheader(BUSINESS_LINES)
    p = PROFILES.get(int(cik))
    if p is None:
        st.info('Aún no hay datos verificados de líneas de negocio, clientes y acuerdos para esta empresa. Puedes consultar sus publicaciones en «Documentos».')
        return
    st.caption(p.period+' · Selección de datos publicados, no un registro completo de contratos')
    _evidence(p.summary)
    for i,m in enumerate(p.mixes):
        if i == 0:
            st.markdown('#### '+m.title)
            _mix(m)
        else:
            with st.expander(m.title):
                _mix(m)
    if p.total_only:
        st.markdown('#### Ventas publicadas')
        _evidence(p.total_only)
    if p.gap:
        st.info(p.gap)
    st.markdown('#### Clientes y concentración')
    for e in p.clients:
        _evidence(e)
    if not p.clients:
        st.write('No hay nombres ni porcentajes de clientes verificados para mostrar.')
    st.markdown('#### Acuerdos comerciales')
    for e in p.agreements:
        _evidence(e)
