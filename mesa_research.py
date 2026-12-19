"""Reviewed public claims for the native dossier. Static evidence, no network or AI on load."""
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Source:
    label: str
    published: str
    url: str
    origin: str


@dataclass(frozen=True)
class Claim:
    kind: str
    title: str
    period: str
    text: str
    refs: tuple[str, ...]
    fresh_days: int | None = None


@dataclass(frozen=True)
class Reading:
    title: str
    lead: str
    claims: tuple[Claim, ...]
    watch: str
    gap: str = ''


SOURCES = {
    'apple_fy': Source('Apple · 10-K FY2026','2026-11-03','https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm','Apple'),
    'apple_tables': Source('Apple · estados consolidados','2026-11-02','https://www.apple.com/newsroom/pdfs/fy2026q4/FY26_Q4_Consolidated_Financial_Statements.pdf','Apple'),
    'apple_q4': Source('Apple · comunicado Q4','2026-11-02','https://www.apple.com/newsroom/2026/11/apple-reports-fourth-quarter-results/','Apple'),
    'apple_ap': Source('AP · Barbara Ortutay','2026-11-02','https://apnews.com/article/apple-earnings-profit-iphone-9698be9e0226091a537611382144eb44','Associated Press'),
    'apple_ms': Source('Morningstar · William Kerwin','2026-11-12','https://www.morningstar.com/stocks/apple-earnings-review-revenue-beats-estimates-memory-crunch-threatens-margins','Morningstar'),
    'idc': Source('IDC · Smartphone Market Share','2026-11-26','https://www.idc.com/tech-market-trends/smartphone-market-share/','IDC'),
    'counterpoint': Source('Counterpoint · lectura preliminar','2026-10-12','https://counterpointresearch.com/en/insights/global-smartphone-shipments-hit-a-new-low-with-20-percent-yoy-decline-lowest-in-14-years','Counterpoint'),
    'analysis_group': Source('Analysis Group · estudio y metodología','2026-06-04','https://www.apple.com/newsroom/pdfs/Apples_Global_App_Store_Ecosystem_and_Its_Growth_2025.pdf','Analysis Group (apoyo de Apple)'),
    'race_fy': Source('Ferrari · 20-F FY2025','2026-02-19','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/race-20251231.htm','Ferrari'),
    'race_q3': Source('Ferrari · resultados Q3 archivados en SEC','2026-11-03','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000141/fnvq32026results.htm','Ferrari'),
    'race_cnbc': Source('CNBC · Michael Wayland','2026-11-03','https://www.cnbc.com/2026/11/03/ferrari-race-earnings-q3-2026.html','CNBC'),
    'race_ms': Source('Morningstar · Rella Suskin','2026-11-03','https://global.morningstar.com/it/azioni/trimestrale-ferrari-i-ricavi-crescono-grazie-serie-speciali-e-personalizzazioni','Morningstar'),
    'race_reuters': Source('Reuters · vía Euronext','2026-11-03','https://live.euronext.com/en/financial-news/ferrari-lifts-forecasts-after-outperformance-luce-ev-demand-strong','Reuters'),
    'race_plan': Source('Ferrari · plan 2030','2025-10-09','https://www.ferrari.com/en-EN/corporate/articles/ferrari-capital-markets-day-2030-strategic-plan','Ferrari'),
}
KINDS = {'reported':'Cuentas o datos publicados','management':'Explicación de la dirección','guide':'Guía de la dirección',
         'press':'Prensa independiente','analyst':'Opinión individual, no consenso','sector':'Estudio sectorial',
         'sponsored':'Estudio con apoyo del emisor','method':'Método de lectura','regulator':'Fuente regulatoria'}


def c(kind,title,period,text,*refs,fresh=None):
    return Claim(kind,title,period,text,tuple(refs),fresh)


CONTENT = {
    320193:{
        'Resumen':Reading('iPhone marca la escala; Servicios aporta margen',
            'Apple combina dispositivos y servicios. El crecimiento de la facturación no implica que suba lo mismo el número de teléfonos vendidos.',(
            c('reported','Punto de partida','FY2026 · cierre 26/09/2026','Ventas de 478.834 M USD (+15,1% interanual). iPhone aportó el 53,1% y Servicios el 25,8% del total. Son categorías de facturación; los segmentos declarados son geográficos.','apple_fy','apple_tables'),
            c('sector','Una lectura distinta del mercado','Tercer trimestre natural de 2026','IDC estima que Apple ganó cuota mundial de envíos, del 18,2% al 22,2%, aunque sus unidades cayeron 3,9%. No es una medición de ingresos de Apple.','idc'),
            c('analyst','El crecimiento no elimina el riesgo de coste','12/11/2026, tras Q4 FY2026','William Kerwin (Morningstar) señala el coste y la disponibilidad de memoria como riesgos para el margen, no como un impacto ya confirmado.','apple_ms')),
            'Compara ingresos de iPhone, crecimiento de Servicios y margen de Productos con el mismo periodo del año anterior.','Consenso verificable: N/D.'),
        'Modelo de negocio':Reading('Apple: cómo gana dinero',
            'El iPhone sigue siendo el principal negocio de Apple. Los servicios representan una parte menor de las ventas, pero dejan más margen bruto por dólar vendido.',(
            c('reported','El hardware vende; los servicios amplían el margen','FY2026 · cierre 26/09/2026','iPhone generó 254.098 M USD. Servicios incluye iCloud, publicidad, licencias y pagos: no es todo suscripción. Su margen bruto fue 76,2%, frente al 39,3% en Productos. Se calcula con los costes publicados; no son márgenes operativos por negocio.','apple_fy','apple_tables'),
            c('sector','Más ingresos del iPhone no prueban más unidades','Q4 fiscal de Apple al 26/09/2026 y Q3 natural de 2026','Los ingresos trimestrales de iPhone subieron 17,5%. IDC estima que los envíos nuevos de Apple cayeron 3,9%, frente al 21,2% del mercado; su cuota subió del 18,2% al 22,2%. Counterpoint también observó una caída cercana al 20% en su lectura preliminar. Son unidades estimadas y periodos distintos de los ingresos.','apple_tables','idc','counterpoint'),
            c('press','Resultados frente a lo esperado','Q4 FY2026, publicado 02/11/2026','AP informó de ventas superiores a lo esperado. Apple declaró margen bruto del 47,9%, con cerca de un punto favorable por devoluciones arancelarias. Son datos del trimestre, no un efecto recurrente.','apple_ap','apple_q4'),
            c('analyst','Memoria: precio y oferta','Nota del 12/11/2026','Morningstar señala que el encarecimiento y la disponibilidad de memoria pueden presionar el margen. No es previsión del emisor ni consenso.','apple_ms'),
            c('sponsored','Qué mide el estudio del App Store','Año natural 2025','Analysis Group estima que el ecosistema facilitó más de 1,4 billones de USD en transacciones. La investigación contó con apoyo de Apple y mide actividad facilitada, no ingresos ni comisiones de Apple.','analysis_group')),
            'En el próximo cierre, vigila ventas de iPhone frente a envíos sectoriales, crecimiento de Servicios y margen de Productos sin ajustes puntuales.','Aporte exacto de precio, mezcla y unidades a iPhone: N/D.'),
    },
    1648416:{
        'Resumen':Reading('Más ingresos sin más entregas',
            'En Ferrari no basta contar coches. La gama, las personalizaciones y los ingresos de marca pueden mover los resultados aunque bajen las entregas.',(
            c('reported','El trimestre en cifras','Q3 2026 · cierre 30/09/2026','Ferrari publicó ingresos de 1.896 M EUR (+7%) y 563 M EUR de EBIT; el margen operativo fue 29,7%. Las entregas fueron 3.368 frente a 3.401 un año antes. No es un dato anual ni una previsión.','race_q3'),
            c('press','El contraste de volumen y guía','Cobertura de 03/11/2026','CNBC destacó que mejoró la guía mientras bajaban las entregas de los nueve primeros meses. El menor volumen acumulado no mide el efecto de la gama en el trimestre.','race_cnbc','race_q3'),
            c('analyst','La mezcla puede normalizarse','Nota de resultados de 03/11/2026','Rella Suskin (Morningstar) señala la alta presencia de series especiales y considera que puede bajar su peso en el futuro. Es una lectura individual.','race_ms')),
            'Al leer el próximo resultado, revisa las entregas por gama junto con ingresos, margen y caja; no extrapoles este trimestre.','Consenso verificable: N/D.'),
        'Modelo de negocio':Reading('Ferrari: qué cobra por coche y por marca',
            'Ferrari cobra por coches, personalizaciones y recambios. También obtiene ingresos de patrocinios, carreras y marca. La mezcla explica por qué las ventas y el número de entregas pueden ir en direcciones distintas.',(
            c('reported','Tres actividades, no tres márgenes','Q3 2026 · cierre 30/09/2026','Coches y recambios aportaron 1.586 de 1.896 M EUR (83,6%); patrocinio, comercial y marca 220 M EUR, y otros 90 M EUR. Coches y recambios incluye personalización; el desglose no publica beneficio por línea.','race_q3'),
            c('management','Qué atribuye Ferrari a la mezcla','Q3 2026 vs. Q3 2025','Las entregas bajaron de 3.401 a 3.368 mientras crecieron 7% las ventas de coches y recambios. La dirección atribuyó parte del avance a una gama de mayor contribución, al F80 y a la personalización. No es una medición independiente del precio medio.','race_q3'),
            c('analyst','Papel de las series especiales','Nota de resultados de 03/11/2026','Rella Suskin (Morningstar) distingue el peso inusual de las series especiales de lo que espera para la gama regular. No es una previsión de Ferrari ni consenso.','race_ms'),
            c('press','La demanda del eléctrico se sigue por separado','Cobertura de 03/11/2026','Reuters recogió lo que la dirección dijo de la demanda inicial del Luce. Los comentarios sobre pedidos no equivalen a entregas, facturación o margen reconocido.','race_reuters','race_q3')),
            'Cruza entregas y mezcla de modelos con ventas, margen y caja. Vigila si las personalizaciones siguen aportando cuando cambie la gama.','Precio medio por vehículo aislado de recambios y personalización: N/D.'),
    },
}


def _source_ok(source: Source):
    u = urlsplit(source.url)
    return u.scheme == 'https' and bool(u.hostname) and not (u.username or u.password or u.port)


@lru_cache(maxsize=128)
def reading(cik, section, cutoff):
    data = CONTENT.get(int(cik),{}).get(section)
    if not data:
        return None
    visible=[]
    for claim in data.claims:
        refs=tuple(SOURCES[r] for r in claim.refs)
        published=max(date.fromisoformat(ref.published) for ref in refs)
        if published <= cutoff and all(_source_ok(ref) for ref in refs) and not (claim.fresh_days and (cutoff-published).days>claim.fresh_days):
            visible.append(claim)
    # This is one reviewed editorial package; suppress the title, lead and follow-up
    # when a required citation is not yet public or explicitly dated out.
    return data if len(visible) == len(data.claims) else None
