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


SOURCES.update({
    'apple_cf': Source('SEC · flujo de caja de Apple','2026-11-03','https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/R8.htm','Apple'),
    'apple_eu': Source('Apple · condiciones para apps en la UE','2026-08-18','https://www.apple.com/newsroom/2026/08/apple-announces-changes-for-apps-in-the-european-union/','Apple'),
    'samsung_q3': Source('Samsung · comunicado Q3','2026-10-29','https://news.samsung.com/global/samsung-electronics-announces-third-quarter-2026-results','Samsung'),
    'race_interim': Source('Ferrari · informe intermedio SEC','2026-11-03','https://www.sec.gov/Archives/edgar/data/1648416/000162828026069195/ferrarinvinterimreport-093.htm','Ferrari'),
    'race_cf': Source('SEC · flujo de caja de Ferrari','2026-02-19','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/R6.htm','Ferrari'),
    'race_debt': Source('SEC · nota de deuda de Ferrari','2026-02-19','https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/R31.htm','Ferrari'),
    'porsche': Source('Porsche AG · nueve meses 2026','2026-10-27','https://newsroom.porsche.com/en/2026/company/porsche-financial-figures-q3-2026-43487.html','Porsche AG'),
    'race_sole': Source('Il Sole 24 Ore · resultados Q3','2026-11-03','https://en.ilsole24ore.com/art/ferrari-13-per-cent-431-million-profit-in-the-third-quarter-7-per-cent-1896-million-revenue-AJ6hu32B','Il Sole 24 Ore'),
    'ec_dma': Source('Comisión Europea · decisión DMA','2025-04-23','https://digital-markets-act.ec.europa.eu/commission-finds-apple-and-meta-breach-digital-markets-act-2025-04-23_en','Comisión Europea'),
})

for _issuer, _views in {
    320193: {
        'Evolución financiera':Reading('De dónde vino el crecimiento, y cuánto pasó a beneficio',
            'Se distingue un ejercicio completo de un trimestre. Los dos cierres permiten medir el salto, no extrapolarlo.',(
            c('reported','Ingresos, resultado operativo y contribución de iPhone','FY2025 → FY2026 completos · USD','Las ventas pasaron de 416.161 a 478.834 M USD y el resultado operativo de 133.050 a 158.063 M USD. El incremento de iPhone fue de 44.512 M USD, el mayor entre las categorías y aproximadamente el 71% del aumento de ventas del grupo.','apple_fy','apple_tables'),
            c('analyst','Separar el trimestre del año','Q4 FY2026 · nota del 12/11/2026','Morningstar advierte que memoria y suministro complican la lectura de los márgenes futuros. El margen bruto trimestral publicado del 47,9% incluyó cerca de un punto de devolución arancelaria; no se replica en los ejercicios siguientes por defecto.','apple_q4','apple_ms')),
            'Contrasta ventas, margen operativo y caja del mismo ejercicio; vigila si siguen creciendo juntos sin ayudas puntuales.'),
        'Estados contables':Reading('Del resultado al efectivo, sin confundir saldos con flujos',
            'Usa Resultados y Flujos para el periodo, y Balance para el cierre. Las tablas literales de la SEC permanecen disponibles más abajo.',(
            c('reported','Rastrear tres partidas en el mismo ejercicio','10-K FY2026 · cierre 26/09/2026','Apple publicó beneficio neto de 132.175 M USD, flujo de explotación de 145.097 M USD y compras de inmovilizado material de 9.041 M USD. La diferencia de flujo y compras, 136.056 M USD, es descriptiva; no es FCFF ni FCFE de forma automática.','apple_fy','apple_cf'),
            c('method','Balance: liquidez no significa caja excedentaria','Cierre 26/09/2026','Separa efectivo, valores negociables corrientes y no corrientes. No sumes la misma inversión dos veces al comparar liquidez con deuda. Para interpretar las cifras, usa este 10-K, no el comunicado trimestral ni una noticia.','apple_fy')),
            'En Estados contables selecciona el mismo ejercicio, y abre la nota original si una partida no coincide o faltan datos.'),
        'Calidad del negocio':Reading('El margen de Servicios no es caja libre',
            'Para juzgar la calidad, interesa qué convierte margen en caja, cuánto capital exige y si la mejora se repite.',(
            c('reported','Dos márgenes y una reconciliación','FY2026 completo · USD','Margen bruto calculado: 76,2% en Servicios y 39,3% en Productos. El flujo de explotación, 145.097 M USD, supera al beneficio neto de 132.175 M USD; la conciliación incluye partidas no monetarias y cambios de circulante. No es flujo libre después de toda inversión.','apple_fy','apple_cf','apple_tables'),
            c('analyst','Qué puede cambiar la lectura','William Kerwin, 12/11/2026','Morningstar plantea que el coste y la disponibilidad de componentes podrían presionar la rentabilidad. No sustituye las series históricas de márgenes y caja ni permite atribuir al trimestre un coste futuro.','apple_ms')),
            'Compara conversión de caja, inventario, proveedores y remuneración en acciones durante varios cierres.','ROIC normalizado comparable: N/D.'),
        'Comparables':Reading('Samsung sirve para comparar móviles, no grupos enteros',
            'La unidad de comparación cambia la conclusión. Un envío es una unidad; el margen es una relación entre ventas y costes; y un múltiplo necesita bases comparables.',(
            c('sector','Cuota con la misma metodología','IDC · Q3 natural de 2026, datos finales','IDC mide envíos nuevos de marca, no ventas al consumidor ni ingresos. Usa su tabla única para contrastar Apple y Samsung, sin mezclar las cifras preliminares de otro proveedor.','idc'),
            c('reported','El grupo comparable también tiene otros negocios','Apple FY2026 y Samsung Q3 natural 2026 · comparación cualitativa','Apple combina Productos y Servicios; Samsung incluye semiconductores y otros negocios además de móviles. Los márgenes consolidados no son márgenes de teléfonos y sus periodos y monedas no están homologados aquí.','apple_fy','samsung_q3')),
            'Usa la comparación de envíos solo para teléfonos y los ratios de la ficha solo con ejercicios y definiciones alineados.','Múltiplo comparable de teléfonos: N/D.'),
        'Riesgos':Reading('Suministro, aranceles y reglas del App Store',
            'Los riesgos afectan a líneas distintas: el coste de fabricar el dispositivo y las condiciones para monetizar los servicios no son lo mismo.',(
            c('reported','Dependencia y sensibilidad en Productos','10-K FY2026 y Q4 FY2026','Apple declara dependencias de fabricantes externos y de proveedores únicos o limitados para ciertos componentes. El reembolso arancelario favoreció en torno a un punto el margen bruto trimestral; no es un beneficio permanente.','apple_fy','apple_q4'),
            c('analyst','Memoria como riesgo, no efecto medido','12/11/2026','Morningstar relaciona la oferta de memoria con el coste y la disponibilidad de productos. Es una lectura del analista, no una cuantificación del efecto futuro.','apple_ms'),
            c('regulator','Qué dijo el regulador','Decisión de la Comisión Europea de 23/04/2025','La Comisión determinó que Apple incumplió la obligación de permitir que los desarrolladores dirigieran a los usuarios a ofertas alternativas. Es el contenido de la decisión publicada en 2025, no un estado actualizado del expediente.','ec_dma'),
            c('management','Condiciones de distribución en la UE','Actualización publicada por Apple el 18/08/2026','Apple anunció cambios para las apps distribuidas en la UE. La comunicación es la postura y documentación del emisor; no acredita que concluya un procedimiento ni cuantifica impacto sobre ingresos o comisiones.','apple_eu')),
            'Sigue el margen bruto de Productos sin efectos puntuales y la aplicación efectiva de cambios de distribución.','Impacto futuro de componentes, aranceles y cambios del App Store: N/D.'),
        'Contexto reciente':Reading('Qué fue noticia y qué quedó sin resolver',
            'La actualidad de la ficha no es un feed de precios. Estas referencias explican el cierre de septiembre y cuándo se publicaron.',(
            c('reported','Resultados publicados','Q4 FY2026 · 02/11/2026','Apple publicó 114.477 M USD de ingresos y 31.573 M USD de Servicios. El crecimiento del trimestre no es el crecimiento de todo el FY.','apple_q4','apple_tables',fresh=90),
            c('press','Cómo se leyó el resultado','02/11/2026 · Associated Press','AP informó que las ventas batieron expectativas al cubrir los primeros resultados presentados con John Ternus. La noticia no permite reconstruir una serie de consenso.','apple_ap',fresh=90),
            c('analyst','Riesgo que sigue abierto','12/11/2026','Morningstar centró su análisis en memoria y márgenes; es la opinión de un analista.','apple_ms',fresh=90)),
            'Cuando se publique el siguiente cierre, revisa ingresos de Servicios y margen sin reembolsos puntuales.','Consenso de analistas: N/D.'),
        'Documentos':Reading('La fuente correcta depende de la pregunta',
            'El 10-K, el comunicado y una nota externa pueden coincidir sin medir lo mismo ni tener la misma autoridad.',(
            c('method','10-K para cuentas anuales y riesgos','FY2026 · 10-K publicado 03/11/2026','Busca actividad y riesgos en el 10-K y las partidas concretas en sus estados. Para el efectivo, el estado SEC permite contrastar con el comunicado del emisor. Dos versiones de Apple no son dos fuentes independientes.','apple_fy','apple_cf','apple_q4'),
            c('sponsored','Metodología externa para ecosistema','Año natural 2025 · estudio publicado 04/06/2026','El estudio de Analysis Group, con apoyo de Apple, sirve para entender qué cuenta como transacción facilitada. No reemplaza la línea de Servicios de la cuenta anual.','analysis_group','apple_fy')),
            'Registra siempre periodo, unidad y fecha de publicación; no cites un informe anual como si cubriera resultados de otro trimestre.'),
        'Escenarios e informe':Reading('Una sensibilidad no es una estimación de Apple',
            'El informe preparado resume evidencia fechada. El simulador conserva sus propios supuestos y no mueve el DCF.',(
            c('reported','El denominador tiene dos usos distintos','FY2026 y portada del 10-K · USD','El BPA anual se calcula con acciones medias del ejercicio. El conteo de portada está fechado y sirve para otra pregunta. Si pruebas un cambio hipotético de beneficio con acciones medias constantes, no estás calculando acciones en circulación ni dilución puntual.','apple_fy','apple_tables'),
            c('analyst','Condición que puedes poner a prueba','Nota del 12/11/2026','La lectura sobre presión de memoria sirve para plantear una sensibilidad de márgenes, no para copiar un objetivo bursátil ni inferir un consenso.','apple_ms')),
            'Separa un caso con margen presionado de tu caso base y escribe el supuesto antes de comparar.','Proyección propia de Apple y consenso homogéneo: N/D.'),
    },
    1648416: {
        'Evolución financiera':Reading('El avance de Ferrari no se explica contando coches',
            'Separa el ejercicio auditado, el trimestre y los nueve meses antes de explicar la evolución.',(
            c('reported','Cierres y comparaciones válidas','FY2025 y Q3 2026 · EUR','Ventas anuales FY2025 de 7.146 M EUR. En Q3 2026 fueron 1.896 M EUR frente a 1.766 M EUR, y el margen EBIT subió de 28,4% a 29,7%. No anualices el trimestre ni lo compares directamente con FY2025.','race_fy','race_interim','race_q3'),
            c('analyst','La mezcla no es una tendencia garantizada','Nota del 03/11/2026','Morningstar distingue el aporte de personalizaciones y series especiales de lo que puede sostener la gama habitual. Es una interpretación de Rella Suskin.','race_ms')),
            'Vigila si las mejoras de ingresos y margen persisten tras el cambio de modelos y separa moneda declarada de crecimiento a tipo constante.'),
        'Estados contables':Reading('La caja industrial no es la caja de todo Ferrari',
            'Para conciliar un importe, usa la línea original, la misma unidad y el mismo perímetro.',(
            c('reported','Cuentas IFRS y nota de deuda','20-F FY2025 · cierre 31/12/2025','El estado anual distingue compras de inmovilizado material e inversión en intangibles. La nota de deuda incluye arrendamientos dentro del total; no añadas ese pasivo otra vez.','race_fy','race_cf','race_debt'),
            c('method','Dos flujos libres para dos perímetros','Q3 2026 no auditado · EUR','Ferrari publicó 511 M EUR de flujo libre consolidado y 567 M EUR industrial, conciliados en su comunicado. Para auditar las cuentas, abre los estados intermedios; no compares deuda consolidada con caja industrial como si fueran el mismo perímetro.','race_q3','race_interim')),
            'Abre los estados IFRS para la línea original y consulta la conciliación antes de usar cualquier medida industrial.'),
        'Calidad del negocio':Reading('El circulante también puede impulsar la caja',
            'La calidad del negocio no se deduce de un solo trimestre de caja récord. Importan persistencia, mezcla e inversión.',(
            c('reported','Margen y caja no cuentan lo mismo','Q3 2026 · cierre 30/09/2026','Ferrari publicó un margen EBIT del 29,7% y flujo libre industrial de 567 M EUR, frente a 396 M EUR en el comparable reexpresado. El comunicado indica el ajuste del comparativo y concilia perímetro industrial y consolidado.','race_q3','race_interim'),
            c('management','Factores que explicó la dirección','Q3 2026 · publicado 03/11/2026','Ferrari atribuye parte de la caja industrial a rentabilidad y circulante favorable, compensados en parte por inversión. No todo el avance es un cambio permanente de rentabilidad.','race_q3')),
            'Cruza margen operativo, circulante e inversión material e intangible a lo largo de varios cierres.','ROIC normalizado comparable: N/D.'),
        'Comparables':Reading('Ferrari y Porsche: el volumen y la mezcla no se leen igual',
            'Los dos fabricantes ofrecen un contraste de estrategia, pero difieren en escala, gama y financiación.',(
            c('reported','Mismo periodo, perímetros y mezcla distintos','Nueve meses a 30/09/2026 · EUR','Ferrari publicó margen EBIT de 30,2%; Porsche AG publicó rentabilidad operativa sobre ventas del grupo de 6,9%. Son métricas de grupo de sus respectivas fuentes. No es una comparación de un modelo, de precio por coche ni de múltiplo.','race_q3','porsche'),
            c('management','Porsche identificó efectos no repetibles','Porsche AG, comunicado de 27/10/2026','Porsche relacionó su mejora con precios y mezcla, y señaló costes de realineamiento en el año comparable y efectos de desinversiones en la caja. Distingue esos factores de la marcha del negocio.','porsche')),
            'Compara márgenes solo con definiciones y periodos alineados; revisa el alcance de servicios financieros y las partidas puntuales.','Múltiplos homologados y cuota en un segmento común: N/D.'),
        'Riesgos':Reading('Transición de gama, inversión y aceptación del eléctrico',
            'La fortaleza de marca no elimina el riesgo de calendario, coste o demanda. Los pedidos no son ventas reconocidas.',(
            c('reported','Qué identifica el 20-F','FY2025, publicado 19/02/2026','Ferrari identifica aceptación de nuevos modelos, competencia tecnológica, exposición cambiaria y capacidad de mantener el atractivo de marca. No los transformes en un impacto numérico no publicado.','race_fy'),
            c('press','Cómo se interpretó el arranque del Luce','Reuters, 03/11/2026','Reuters informó de comentarios de Ferrari sobre la demanda inicial del Luce. Eso no certifica entregas, margen o tasas de conversión de la cartera.','race_reuters'),
            c('guide','El horizonte 2030 es un plan','Plan de dirección publicado 09/10/2025','La dirección presentó objetivos para 2030 y una estrategia con varias tecnologías de propulsión, no una mezcla de ventas ya lograda.','race_plan')),
            'Sigue entregas de nuevos modelos, inversión y margen de varios cierres; no tomes una cartera de pedidos como ingreso.','Efecto cuantificado conjunto sobre margen y caja: N/D.'),
        'Contexto reciente':Reading('El resultado de septiembre y la guía no son lo mismo',
            'El resultado describe lo ocurrido; la guía es lo que esperaba la dirección al publicar. Se mantienen etiquetas y fechas separadas.',(
            c('reported','Lo publicado','Q3 2026 · 03/11/2026','Ingresos de 1.896 M EUR y EBIT de 563 M EUR. El informe intermedio especifica que los estados trimestrales no están auditados.','race_q3','race_interim',fresh=90),
            c('guide','Revisión de la dirección','Guía FY2026 publicada el 03/11/2026','Ferrari elevó su guía de ingresos de aproximadamente 7.600 a 7.650 M EUR; citó personalizaciones, mejor mezcla y un efecto cambiario menos adverso que el previsto. No es el resultado del año.','race_q3',fresh=90),
            c('press','Cobertura independiente','03/11/2026 · CNBC e Il Sole 24 Ore','La prensa cubrió la mejora de la guía y los resultados. CNBC señaló la caída de entregas acumuladas frente al año anterior. Ninguna noticia sustituye el dato del cierre anual.','race_cnbc','race_sole',fresh=90)),
            'Al publicarse el año, compara contra la guía vigente de la dirección y explica cualquier diferencia de mezcla o moneda.','Consenso de analistas: N/D.'),
        'Documentos':Reading('Qué documento usar para comprobar cada cifra',
            'El archivo de la SEC, el comunicado de resultados y el plan estratégico resuelven preguntas distintas.',(
            c('method','Estándar anual y notas de balance','20-F FY2025 · 19/02/2026','Para flujos, deuda y arrendamientos usa el 20-F y sus notas. La nota de deuda indica qué arrendamientos ya están incluidos.','race_fy','race_debt'),
            c('method','Estado intermedio, comunicado y objetivos','Q3 2026 no auditado / plan 2030','El informe intermedio aporta estados y notas IFRS; el comunicado explica guía y conciliaciones industriales. Dos documentos del mismo emisor no equivalen a dos confirmaciones independientes. El plan 2030 es prospectivo.','race_interim','race_q3','race_plan')),
            'Cita el documento de la fecha y base exactas: año, tres meses o acumulado, y EUR nominal o constantes.'),
        'Escenarios e informe':Reading('El escenario depende de los supuestos, no del titular',
            'La ficha explica el modelo; el informe preparado y el simulador manual siguen separados entre sí y del DCF.',(
            c('guide','No traslades una guía a un precio objetivo','Guía FY2026 publicada 03/11/2026','La guía de Ferrari es prospectiva y no un resultado publicado. En un escenario, cambios de mezcla, volúmenes o márgenes son hipótesis independientes, no un pronóstico del emisor.','race_q3','race_plan'),
            c('method','Cuándo se puede hablar de BPA','FY2025 y Q3 2026 · EUR','Usa beneficio y acciones medias diluidas del mismo periodo para ilustrar un cambio hipotético de BPA. Ese denominador no mide acciones actuales; no convierte el ejercicio en valoración por acción.','race_fy','race_interim')),
            'Compara un caso con menor contribución de series especiales y otro con inversión superior, sin presentar ninguno como señal de compra.','Proyección de BPA homologada y valoración de consenso: N/D.'),
    },
}.items():
    CONTENT[_issuer].update(_views)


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
