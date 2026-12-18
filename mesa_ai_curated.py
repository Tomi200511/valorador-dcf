"""Small source-checked coverage set. Other issuers use the EDGAR adapter or N/D."""
from datetime import date

APPLE_SEC='https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm'
APPLE_RESULTS='https://www.apple.com/newsroom/2026/11/apple-reports-fourth-quarter-results/'
APPLE_TABLES='https://www.apple.com/newsroom/pdfs/fy2026q4/FY26_Q4_Consolidated_Financial_Statements.pdf'
SAMSUNG='https://news.samsung.com/global/samsung-electronics-announces-third-quarter-2025-results'
FERRARI_FY='https://www.ferrari.com/en-EN/corporate/articles/2025-full-year-and-fourth-quarter-financial-results'

SOURCES={
  'apple_business':(APPLE_SEC+'#i719388195b384d85a4e238ad88eba90a_13','Apple 10-K FY2025 · Business','2025-10-31'),
  'apple_risks':(APPLE_SEC+'#i719388195b384d85a4e238ad88eba90a_52','Apple 10-K FY2025 · Risk Factors','2025-10-31'),
  'apple_results':(APPLE_RESULTS,'Apple Newsroom · resultados','2026-11-02'),
  'apple_tables':(APPLE_TABLES,'Apple · estados consolidados no auditados','2026-11-02'),
  'samsung':(SAMSUNG,'Samsung · resultados','2025-10-30'),
  'ferrari_fy':(FERRARI_FY,'Ferrari · resultados preliminares','2026-02-10'),
}
DATA={
  320193:{
    'business':('Apple diseña y vende iPhone, Mac, iPad y otros dispositivos. También cobra por servicios como soporte y almacenamiento; el informe distingue ambos tipos de ingreso.', 'Hecho atribuido al emisor','2025-09-27',('apple_business',)),
    'segments':('Apple desglosa las ventas por áreas geográficas y, por separado, por categorías como iPhone, Mac y Servicios. El desglose por producto no se utiliza aquí como margen operativo de un segmento.', 'Hecho atribuido al emisor','2026-09-26',('apple_tables',)),
    'competition':('Samsung vende sus teléfonos Galaxy y reporta resultados de modelos premium. Es una referencia de competencia en teléfonos, no una comparación de cuota o valoración para toda Apple.', 'Contexto de competencia verificado','2025-10-30',('apple_business','samsung')),
    'risk':('Apple señaló que la exposición internacional y su cadena de suministro la hacen sensible al entorno económico, las divisas y los conflictos comerciales. Para seguir esa exposición, contrasta los márgenes y las explicaciones de la dirección; el informe no fija un efecto futuro concreto.', 'Riesgo declarado y señal de seguimiento','2025-09-27',('apple_risks',)),
    'recent':('En los resultados del ejercicio cerrado en septiembre de 2026, Apple informó de un récord en ventas trimestrales de Servicios y de un efecto favorable de los reembolsos arancelarios en el margen bruto trimestral.', 'Comunicado del emisor','2026-11-02',('apple_results',)),
    'why':('El comunicado se publicó al cierre de resultados. Para comparar el margen del trimestre, separa el efecto puntual de los reembolsos arancelarios del avance subyacente. Un récord trimestral de Servicios no prueba por sí solo que el crecimiento vaya a continuar.', 'Interpretación','2026-11-02',('apple_results',)),
  },
  1648416:{
    'business':('Ferrari vende deportivos, personalizaciones y recambios. También obtiene ingresos de patrocinios, carreras, licencias y actividades de marca. En sus resultados describe una estrategia de controlar las entregas y cuidar la mezcla de modelos.', 'Hecho atribuido al emisor','2025-12-31',('ferrari_fy',)),
    'segments':('Ferrari separa coches y recambios, patrocinios/comercial/marca y otras actividades. Estos desgloses de ingresos no se tratan como márgenes operativos por línea.', 'Hecho atribuido al emisor','2025-12-31',('ferrari_fy',)),
    'risk':('Ferrari señaló exposición a aranceles sobre coches europeos en EE. UU. y a cambios de divisas. Para seguir su efecto conviene contrastar márgenes, precios y políticas de cobertura; no se presume cuánto pesarán en ejercicios posteriores.', 'Riesgo declarado y señal de seguimiento','2025-12-31',('ferrari_fy',)),
  },
}


def verified(cik, cutoff):
    for name,(text,kind,on,ids) in DATA.get(cik,{}).items():
        if date.fromisoformat(on)>cutoff or any(date.fromisoformat(SOURCES[id][2])>cutoff for id in ids):continue
        if name in {'recent','why'} and (cutoff-date.fromisoformat(on)).days>90:continue
        yield name,text,kind,on,ids
