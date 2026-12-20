"""Reviewed public evidence for the AAPL/RACE dossier pilot. No provider or account calls."""
from datetime import date

SOURCES = {
    'aapl-sec': ('Apple · 10-K FY2026', '2026-11-03', 'https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm'),
    'aapl-results': ('Apple · resultados Q4 FY2026', '2026-11-02', 'https://www.apple.com/newsroom/2026/11/apple-reports-fourth-quarter-results/'),
    'aapl-tables': ('Apple · estados adjuntos a resultados', '2026-11-02', 'https://www.apple.com/newsroom/pdfs/fy2026q4/FY26_Q4_Consolidated_Financial_Statements.pdf'),
    'aapl-q-sec': ('Apple · resultados archivados en SEC (misma fuente)', '2026-11-02', 'https://www.sec.gov/Archives/edgar/data/320193/000032019326000024/a8-kex991q4202609262026.htm'),
    'race-sec': ('Ferrari · 20-F FY2025', '2026-02-19', 'https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/race-20251231.htm'),
    'race-fy': ('Ferrari · resultados FY2025', '2026-02-10', 'https://www.ferrari.com/en-EN/corporate/articles/2025-full-year-and-fourth-quarter-financial-results'),
    'race-q': ('Ferrari · resultados Q3 2026 archivados en SEC', '2026-11-03', 'https://www.sec.gov/Archives/edgar/data/1648416/000164841626000141/fnvq32026results.htm'),
    'race-cmd': ('Ferrari · plan de la dirección presentado en 2025', '2025-10-09', 'https://www.ferrari.com/en-EN/corporate/articles/ferrari-capital-markets-day-2030-strategic-plan'),
    'alphabet': ('Alphabet · 10-K FY2025', '2026-02-05', 'https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm'),
    'aston': ('Aston Martin · comunicado FY2025', '2026-02-25', 'https://otp.tools.investis.com/clients/uk/astonmartin/rns/regulatory-story.aspx?newsid=2036147'),
}
# heading, takeaway, interpretation, scope, source IDs. Recent takes expire; archival examples carry their period explicitly.
DOSSIER = {
    320193: {
        'Resumen': ('Dispositivos y servicios, dos motores distintos',
            'Apple diseña y vende dispositivos, y obtiene ingresos de servicios como soporte, nube, publicidad y suscripciones. La cuenta separa productos de servicios; iPhone sigue siendo la mayor categoría de ventas del FY2026.',
            'La pregunta clave: si la venta de dispositivos se enfría, observa si Servicios compensa en ingresos y margen, sin dar ese efecto por hecho.', 'FY2026 · cierre 26/09/2026', ('aapl-sec','aapl-tables')),
        'Modelo de negocio': ('Qué vende Apple y cómo lo cobra',
            'iPhone, Mac, iPad y otros dispositivos se venden a través de tiendas, venta directa y socios. En servicios, las vías de ingreso incluyen, entre otras, suscripciones, publicidad y soporte. Apple publica ventas por categoría, pero sus segmentos declarados son geografías.',
            'Hardware y servicios comparten clientes, pero el gráfico no mide usuarios, ingresos recurrentes ni rentabilidad de una división. Para medir dependencia del iPhone, compara su peso en el total de cada ejercicio.', 'FY2025 y FY2026', ('aapl-sec','aapl-tables')),
        'Evolución financiera': ('Qué creció entre los dos últimos cierres del gráfico de referencia',
            'Entre FY2025 y FY2026 las ventas subieron de 416.161 a 478.834 M USD y el resultado operativo, de 133.050 a 158.063 M USD. iPhone registró el mayor aumento absoluto entre las categorías del desglose de ventas.',
            'El gráfico histórico de la ficha separa beneficios, caja y deuda. No extrapoles esos dos cierres: además de ventas, comprueba margen, gasto y conversión en efectivo.', 'FY2025 y FY2026 · dos ejercicios completos', ('aapl-sec','aapl-tables')),
        'Estados contables': ('Cómo leer las tres cuentas juntas',
            'Resultados explica ventas y gastos del periodo; Balance muestra activos y obligaciones en la fecha de cierre; Flujos reconcilia el beneficio con el efectivo. En Apple, la caja disponible en balance no incluye automáticamente todos los valores negociables.',
            'Abre el mismo ejercicio en las tres pestañas: busca ventas y beneficio en Resultados, efectivo y valores negociables por separado en Balance, y compras de inmovilizado en Flujos.', '10-K FY2026 · cuentas consolidadas', ('aapl-sec','aapl-tables')),
        'Calidad del negocio': ('Rentabilidad y conversión en efectivo',
            'En FY2026 Apple registró 132.175 M USD de beneficio neto y 145.097 M USD de caja operativa. El estado de flujos muestra que el puente incluye amortización, pagos basados en acciones y cambios en el circulante. La caja operativa no equivale a beneficio ni a flujo disponible para valorar.',
            'Contrasta ambos durante varios años. Si se separan, identifica qué parte proviene de inventarios, proveedores o partidas no monetarias antes de hablar de mejora estructural. ROIC normalizado: N/D.', 'FY2026 · ejercicio completo', ('aapl-sec','aapl-tables')),
        'Comparables': ('Compara el negocio que compite, no todo el grupo',
            'Alphabet ofrece Android y dispositivos, pero declara que los ingresos de Google Services proceden sobre todo de publicidad. Sirve como referencia para plataformas móviles, no como sustituto de Apple ni como comparable puro de venta de dispositivos.',
            'Los ratios de la ficha permiten explorar márgenes y caja en ejercicios alineados. Revisa el calendario fiscal, la mezcla de negocio y las definiciones. Cuota de mercado y valoración relativa comparable: N/D.', 'Apple FY2026 y Alphabet FY2025 · comparación cualitativa', ('aapl-sec','alphabet')),
        'Riesgos': ('Costes, cadena de suministro y presión sobre márgenes',
            'Apple declara dependencia de socios de fabricación externos, proveedores únicos o limitados en algunos componentes y exposición a aranceles. En Q4 FY2026 declaró un efecto favorable en margen bruto de aproximadamente un punto porcentual por reembolsos arancelarios.',
            'Vigila margen de productos y costes de componentes. Separar ese reembolso de la operación ayuda a no atribuir al negocio una mejora que podría no repetirse. Impacto futuro: N/D.', '10-K FY2026 y comunicado Q4 FY2026', ('aapl-sec','aapl-results')),
        'Contexto reciente': ('Por qué importa el cierre de resultados',
            'Apple comunicó un máximo trimestral de Servicios y un efecto favorable de las devoluciones arancelarias en el margen bruto. Salió con los resultados de septiembre, no como revisión de las cuentas de otro periodo.',
            'Sigue el crecimiento de Servicios y el margen de productos sin el efecto puntual. Las noticias y notas que se muestran más abajo aportan contexto, no consenso.', 'Q4 FY2026 · publicado 02/11/2026', ('aapl-results','aapl-q-sec')),
        'Documentos': ('Qué documento resuelve cada duda',
            'El 10-K es la referencia anual. Para un anuncio de resultados, el comunicado adjunto al 8-K da los detalles del trimestre; el enlace de Apple y su copia presentada a la SEC no son dos confirmaciones independientes.',
            'Para citar un dato, apunta al documento del periodo que lo publicó y revisa la unidad y fecha. Los enlaces originales de la ficha no sustituyen el contenido de la publicación.', 'FY2026 y Q4 FY2026', ('aapl-sec','aapl-q-sec')),
        'Escenarios e informe': ('Lee los supuestos aparte de los resultados',
            'El cierre FY2026 aporta la base histórica de beneficio y acciones medias diluidas. El informe separa hechos, observaciones y cambios hipotéticos de BPA; las acciones medias del ejercicio no son acciones en circulación a una fecha concreta.',
            'Un cambio ilustrativo de beneficio no es una proyección de Apple ni una valoración. El simulador manual se mantiene aparte.', 'FY2026 · base histórica', ('aapl-sec','aapl-tables')),
    },
    1648416: {
        'Resumen': ('El valor por coche importa además del número de entregas',
            'Ferrari obtiene ingresos de coches, recambios, patrocinios y marca. Atribuyó parte de la mejora del tercer trimestre de 2026 a series de mayor contribución y personalizaciones, mientras renovaba su gama.',
            'Para entender el crecimiento, sigue la mezcla de modelos y el margen además de las entregas. El efecto descrito por la dirección no garantiza el margen del próximo trimestre.', 'FY2025 y Q3 2026', ('race-sec','race-q')),
        'Modelo de negocio': ('Coches exclusivos, personalización e ingresos de marca',
            'Ferrari gana por coches y recambios y también por patrocinio, ingresos comerciales de carreras y marca. La dirección describe una estrategia de producir volúmenes limitados por modelo. En el trimestre de septiembre de 2026, la cifra de coches y recambios incluye el efecto de las personalizaciones.',
            'Un aumento de ventas puede venir de la mezcla o el importe por coche y no necesariamente de vender más coches. El gráfico muestra ingresos por actividad, no beneficios por línea.', 'Q3 2025 y Q3 2026 · mismo trimestre fiscal', ('race-sec','race-cmd','race-q')),
        'Evolución financiera': ('Resultados anuales y trimestre reciente, sin sumarlos',
            'Ferrari informó de ingresos de 7.146 M EUR (+7 %) en FY2025. En Q3 2026, comunicó 1.896 M EUR de ingresos y 563 M EUR de EBIT. Atribuyó parte de la mejora del EBIT trimestral al F80 y a la personalización; amortización y comercialización compensaron parte.',
            'Compara el trimestre con el mismo del año anterior, y usa el gráfico de la ficha para comparar ejercicios. No multipliques este trimestre por cuatro: las entregas y lanzamientos no son uniformes.', 'FY2025 y Q3 2026 · periodos separados', ('race-fy','race-q')),
        'Estados contables': ('Cuentas consolidadas frente a medidas industriales',
            'El 20-F presenta los estados IFRS consolidados en euros. En el comunicado trimestral, Ferrari distingue el flujo de caja libre industrial del flujo de caja libre del grupo con una conciliación que separa servicios financieros.',
            'Para comparar caja o deuda, comprueba primero si la cifra es industrial o consolidada. No restes deuda industrial de un flujo consolidado como si representaran el mismo perímetro.', '20-F FY2025 y comunicado Q3 2026', ('race-sec','race-q')),
        'Calidad del negocio': ('Margen, circulante y renovación de la gama',
            'Ferrari publicó un margen EBIT del 29,7 % y flujo de caja libre industrial de 567 M EUR en Q3 2026. Atribuyó la caja industrial a la rentabilidad y al circulante favorable, en parte compensados por la inversión.',
            'Para comprobar que la caja es sostenible, contrástala con las compras de inmovilizado y la evolución del circulante en varios cierres. La caja industrial publicada no es el CFO menos CapEx consolidado ni un FCFF. ROIC normalizado: N/D.', 'Q3 2026 · preliminar', ('race-q','race-sec')),
        'Comparables': ('Aston Martin como contraste, no como múltiplo automático',
            'Aston Martin vende deportivos de lujo y documenta el peso de las series especiales y la ampliación de la personalización. Su comunicado atribuye parte de la presión sobre sus márgenes de FY2025 a un menor volumen de series especiales y a un entorno comercial difícil.',
            'La referencia ayuda a comparar sensibilidad a la mezcla. Para comparar cifras, separa entregas de ventas mayoristas y distingue los perímetros de servicios financieros. Cuota de mercado y múltiplos homologados: N/D.', 'Ferrari y Aston Martin · FY2025', ('race-sec','aston')),
        'Riesgos': ('Valor de marca, lanzamientos y cambio tecnológico',
            'Ferrari identifica la fortaleza de la marca, la ejecución de lanzamientos y el coste o aceptación de los coches eléctricos como riesgos. La dirección prevé varias tecnologías de propulsión; su mezcla objetivo de modelos es un plan, no un reparto de ventas logrado.',
            'Vigila si las entregas siguen el calendario y si la inversión en nuevas tecnologías coincide con cambios persistentes de margen y caja. El impacto futuro no está cuantificado aquí.', '20-F FY2025 y plan estratégico publicado 09/10/2025', ('race-sec','race-cmd')),
        'Contexto reciente': ('Por qué se revisó la guía en noviembre',
            'Ferrari elevó su previsión anual de ingresos a unos 7.650 M EUR en el comunicado de Q3 2026. Indicó personalizaciones superiores a lo esperado y una mejor mezcla. Es guía de la dirección, no ingresos ya obtenidos ni consenso.',
            'Al publicarse las cuentas anuales, comprueba por separado ingresos, margen y caja. La cobertura y el análisis individual aportan contexto sin sustituir a la fuente original.', 'Q3 2026 · publicado 03/11/2026 · guía FY2026', ('race-q',)),
        'Documentos': ('Dónde verificar históricos, resultados y objetivos',
            'El 20-F es la referencia para estados anuales, riesgos y notas. El 6-K adjunta los resultados del trimestre. El plan de la dirección usa un horizonte distinto y no sustituye a ninguno.',
            'Abre el original de cada cifra y comprueba si es auditada, preliminar o prospectiva. Una copia del mismo comunicado en otro medio sigue siendo el mismo emisor.', 'FY2025, Q3 2026 y plan de 2030', ('race-sec','race-q','race-cmd')),
        'Escenarios e informe': ('Sensibilidad del BPA, no guía de Ferrari',
            'El informe separa las cuentas anuales y la guía trimestral. Los ejemplos de BPA del informe cambian el beneficio respecto de un histórico y mantienen acciones medias diluidas constantes, cuando ambas partidas están verificadas.',
            'Sirven para ver sensibilidad, no para fijar un precio objetivo. El simulador manual conserva sus propios supuestos y no alimenta el DCF.', 'FY2025 y Q3 2026 · periodos separados', ('race-sec','race-q')),
    },
}

# Adjacent like-for-like periods, published units and totals. Keep the RACE interim series separate from AAPL annual.
MIX = {
    320193: ('Ventas por categoría · ejercicios completos', 'M USD', ('FY2025','FY2026'),
             (('iPhone',209586,254098),('Mac',33708,37929),('iPad',28023,27929),('Wearables, hogar y accesorios',35686,35577),('Servicios',109158,123301)),
             (416161,478834),'aapl-tables'),
    1648416: ('Ingresos por actividad · trimestres de septiembre', 'M EUR', ('Q3 2025','Q3 2026'),
              (('Coches y recambios',1479,1586),('Patrocinios, comercial y marca',211,220),('Otros',76,90)),
              (1766,1896),'race-q'),
}


def card(cik, section, cutoff):
    entry = DOSSIER.get(int(cik), {}).get(section)
    if not entry:
        return None
    refs = {sid: SOURCES[sid] for sid in entry[-1]}
    last = max(date.fromisoformat(s[1]) for s in refs.values())
    if last > cutoff or (section == 'Contexto reciente' and (cutoff-last).days > 90):
        return None
    return (*entry[:-1], refs)


def mix(cik, cutoff):
    data = MIX.get(int(cik))
    if not data or date.fromisoformat(SOURCES[data[-1]][1]) > cutoff:
        return None
    return data
