# Valoración DCF Cuantitativa (CAPM | APT | Fama-French 5F)

Aplicación modular en Python y Streamlit para valorar acciones cotizadas mediante Descuento de Flujos de Caja (DCF), comparando el coste del capital propio ($K_e$) y el WACC bajo tres enfoques:

1. **CAPM**: regresión OLS de excesos de retorno ($R_i - R_f$) frente al S&P 500 ($R_m - R_f$).
2. **APT (Macroeconómico)**: regresión OLS múltiple frente a cambios macroeconómicos rezagados descargados de FRED (`CPIAUCSL`, `T10Y2Y`, `INDPRO`, `BAA10Y`).
3. **Fama-French 5 Factores**: regresión OLS múltiple contra `Mkt-RF`, `SMB`, `HML`, `RMW` y `CMA` desde Kenneth French Data Library.

## Estructura del Proyecto

```text
valorador-dcf/
├── requirements.txt      # Dependencias de Python
├── README.md             # Guía de instalación y uso
├── data_loader.py        # SEC EDGAR, FRED y Kenneth French
├── discount_models.py    # Regresiones OLS (CAPM, APT, FF5) y cálculo de WACC
├── dcf_engine.py         # FCFF/WACC, FCFE/Ke, Gordon y sensibilidad 2D
├── sec_client.py          # Peticiones acotadas a EDGAR
├── sec_fundamentals.py    # Selección de datos XBRL por presentación, ejercicio y moneda
├── visitor_prices.py      # Validación del histórico aportado por cada visitante
└── app.py                 # Interfaz Streamlit y gráficos Plotly
```

## Instalación y Ejecución

```bash
python -m venv .venv
source .venv/bin/activate   # En Windows: .venv\Scripts\activate

pip install -r requirements.txt
# Define SEC_CONTACT_EMAIL con un contacto válido del proyecto en tu entorno.
streamlit run app.py
```

### Pruebas y versiones

La app instala `requirements.txt`, con versiones y hashes de las distribuciones comprobadas. `requirements.in` recoge las dependencias directas. Para reproducir la verificación en Python 3.12 y Node 22:

```bash
python -m pip install --require-hashes -r requirements.txt -r requirements-test.txt
python -m pytest -q
node --test test_mesa_*.js test_mesa_scenario.cjs
python build_info.py
```

GitHub Actions ejecuta las mismas pruebas en `main` y en las propuestas de cambios; no requiere credenciales ni llama a servicios de clientes. La prueba externa opcional solo corre si se configura explícitamente un fixture. En la app, **Sensibilidad y Datos Históricos → Versión ejecutada del DCF** muestra el mismo identificador de código y dependencias, más las versiones efectivas de Python y Streamlit. Ese identificador cubre el DCF, no el contenido de la Mesa ni la configuración del servidor.

Guarda las credenciales de Streamlit en Secrets y usa `.env` o `.streamlit/secrets.toml` solo en local. Guarda los CSV privados fuera del repositorio, por ejemplo en `data-private/`. No publiques capturas o logs con claves. Los archivos de configuración local se excluyen con `.gitignore`.

### Streamlit Community Cloud

Selecciona `main`, `app.py` y Python 3.12. En **Advanced settings → Secrets**, añade una línea TOML `SEC_CONTACT_EMAIL = "<correo de contacto del proyecto>"` con tu correo de contacto real. La aplicación usa ese valor solo en la cabecera User-Agent que pide la SEC. No lo publiques en GitHub. Las cuentas se descargan desde los endpoints oficiales de [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces), con límites de tamaño, tiempo y frecuencia.

### Cotizaciones e histórico propios

El motor DCF no rellena automáticamente el precio ni reutiliza un índice de pago. Introduce un precio de referencia en USD para comparar con el valor intrínseco. Sin histórico, usa **WACC manual** para FCFF o **Ke manual** para FCFE. El CSV no reemplaza la cotización de referencia. Para CAPM, APT y Fama-French, aporta niveles mensuales de retorno total de meses consecutivos (61 cierres dan 60 retornos).

```csv
date,ticker,stock_total_return_level,sp500_total_return_level
```

- Usa niveles positivos en USD de retorno total bruto para ambas series, con dividendos reinvertidos. Ajusta la acción por splits y dividendos, con metodología compatible con el índice. Usa **S&P 500 Total Return**, no un índice de precio, un ETF, ni retornos en porcentaje. La app no certifica el proveedor o los ajustes del archivo; esa base se declara al importar. El formato anterior con `sp500_close` no acredita retorno total; descarga la nueva cabecera y vuelve a exportar las dos series correctas, no cambies solo el nombre a una serie de precio.
- La app exige las fechas de cierre real de NYSE/Nasdaq, según el mercado del emisor identificado en EDGAR, y no usa cierres de meses abiertos ni rellena huecos. Si envías datos diarios, se toma únicamente el último cierre real de cada mes incluido. Día no hábil o un mes sin ese cierre produce un aviso. Para el calendario de referencia se usa [exchange_calendars](https://github.com/gerrymanoim/exchange_calendars). Consulta la [metodología oficial de retorno total del índice](https://www.spglobal.com/spdji/en/documents/methodologies/methodology-index-math.pdf?force_download=true).
- Ke no depende de la estructura de capital. Los modelos requieren meses compartidos con sus factores y son exploratorios. El archivo y el precio se usan solo en tu sesión. No aportes datos que no tengas derecho a usar.

### WACC: procedencia y escudo fiscal

En **WACC · deuda, Kd y escudo fiscal**, elige la deuda financiera a valor de mercado en USD y a la misma fecha que el patrimonio (E), o acepta explícitamente deuda SEC como aproximación contable, con ambas fechas a la vista. Si E se estima con precio aportado × acciones básicas SEC ya publicadas, se muestran las fechas de los dos insumos. La deuda del WACC no cambia el puente a patrimonio.

El **Kd marginal** es el coste de endeudarse hoy, no el cupón ni el cociente histórico. Puedes aportar un rendimiento representativo en USD con fuente y fecha, o usar un supuesto manual etiquetado. La app no verifica la fuente aportada. El coste contable (intereses del FY ÷ deuda contable media de dos cierres compatibles) y el tipo efectivo (gasto fiscal ÷ beneficio antes de impuestos del mismo FY) son referencias separadas. Si faltan partidas, quedan en N/D.

Por defecto el WACC no descuenta ahorro fiscal de intereses. Si puedes justificar su uso, aporta tipo marginal, proporción de intereses utilizables y base del supuesto. El ajuste efectivo es el producto de ambos porcentajes; no se importan por defecto el tipo histórico ni un 21 %. Si D = 0 con una base explícita, WACC = Ke. Un insumo pendiente no equivale a cero: el WACC estimado queda en N/D; siguen disponibles Ke cuando hay regresión suficiente y el DCF manual.

### Base del DCF y validez de Gordon

Elige el tipo de flujo y facilita una base en millones USD para los cinco años de crecimiento, o introduce los cinco flujos directamente. El histórico SEC de CFO − CapEx se sigue mostrando, pero no se pasa automáticamente a la valoración: sin reconciliar intereses y financiación no es indistintamente FCFF o FCFE.

- **FCFF empresarial**: descuenta al WACC, obtiene Enterprise Value y requiere conciliar el puente de caja excedentaria, deuda y otras partidas antes de mostrar Equity Value. Una base posible es EBIT × (1 − T) + D&A − CapEx − variación del circulante operativo.
- **FCFE del accionista**: descuenta al coste del capital propio (Ke), obtiene Equity Value y no vuelve a aplicar caja o deuda. Una conciliación desde CFO solo es apropiada si su clasificación contable es compatible y se incluye la financiación neta.
- **Gordon**: el flujo terminal debe ser positivo, y la tasa debe ser positiva y mayor que g. Un flujo inicial negativo no se vuelve positivo por multiplicación. Si hay recuperación justificada, puedes escribir cinco flujos explícitos. La tabla y matriz 7 × 7 usan los mismos criterios; las combinaciones no válidas no dan un precio.

La app no usa el promedio diluido del BPA como denominador. Para calcular por acción, aporta un conteo diluido puntual con fecha o selecciona explícitamente un conteo provisional disponible y acepta su alcance. En FCFF, el patrimonio queda en N/D mientras no se concilie el puente; el EV puede estar disponible. El simulador de beneficios, dividendos y múltiplo de salida de la Mesa no cambia.

**Ejemplo didáctico reproducible (AAPL, sin cotización ni CSV):** elige FCFF empresarial, activa «Introducir los cinco flujos directamente» e introduce `100000` (millones USD) en cada año. Deja la base vacía, pon WACC manual de 9 % y g perpetuo de 2,5 %. El EV es 1.413.856,93 millones USD. El patrimonio y el valor por acción quedan en N/D sin el puente. Los flujos son supuestos, no cifras publicadas ni una valoración de Apple.

## Notas Técnicas

- **Alineación e inferencia mensual**: se excluyen factores del mes en curso. Se ajustan retornos y factores por mes sin rellenar huecos de Rf ni sustituirlos por la tasa prospectiva. Se usa el tramo consecutivo más largo (mínimo 24 meses CAPM y 36 APT/FF5; empate a favor del más reciente), con errores robustos HAC/Newey–West. Se rechazan regresiones sin rango o gravemente colineales; la beta sigue siendo OLS.
- **Fechas y revisiones**: CPI y producción industrial entran rezagados dos meses, curva y diferencial uno. Los rezagos se cuentan en calendario; no constituyen una reconstrucción de publicaciones reales. Las series descargadas pueden incorporar revisiones, incluidos los factores de Kenneth French. Se muestra el intervalo usado, se distingue la fecha de descarga de la fecha de observación y los modelos se identifican como exploratorios. CAPM y FF5 usan retornos contemporáneos en el ajuste descriptivo, no como predictores conocidos al comienzo del mes. No se permite cálculo automático en un corte histórico.
- **Primas**: el factor de IPC del APT es el cambio en la inflación mensual, no una sorpresa frente a expectativas. Sus primas anuales λ son manuales por escenario. Para CAPM, la ERP histórica usa la media aritmética anualizada de excesos de retorno del tramo disponible; sin datos se muestra N/D y se ofrece un control manual.
- **Escalado en APT**: los regresores macroeconómicos se escalan por $\sigma_{\text{mkt}} / \sigma_k$ para expresar las betas en una escala comparable a la beta bursátil sin alterar $R^2$, $t$-stats ni $p$-values (se incluye también `Beta_Raw`).
- **Tasa libre de riesgo**: se usa `GS10` de la Reserva Federal, consultada vía FRED para el descuento prospectivo y `RF` mensual realizado de Fama-French para los excesos históricos. Para CAPM/APT, si faltan demasiados meses en RF, se puede usar el proxy GS10 rezagado dos meses, convertido a mensual y sin relleno. No es el rendimiento de una letra a un mes.
- **Cobertura SEC**: cuentas consolidadas US-GAAP compatibles en USD. Para un 20-F IFRS se muestra el periodo y las cifras de referencia si el mapeo los identifica; el DCF manual usa su moneda de publicación. No se presupone cobertura de bancos, de varias clases de acciones ni de líneas sin etiquetas.
- **Manejo de errores**: si faltan datos, Gordon no cumple su dominio o el flujo terminal es negativo o cero, la interfaz muestra avisos claros y permite ajustar manualmente los parámetros desde la barra lateral.

## Inicio: mercados y noticias

La portada abre por defecto. Reúne gráficos de tres meses de cinco referencias bursátiles, titulares de mercado y una selección fija de seis acciones con sus movimientos. Los widgets oficiales de TradingView se cargan directamente en el navegador, con atribución. El S&P 500 y el Dow Jones se muestran como referencias CFD, no como índice al contado; Nasdaq 100 y Nikkei 225 son cierres diarios vía FRED. Las cotizaciones pueden llevar retraso. Ni los precios ni los titulares se extraen, guardan o pasan al DCF. Desde las pestañas superiores puedes abrir la Mesa de análisis o el Valorador DCF.

### Estadísticas clave de la empresa

En **Mesa de análisis → Empresa → Resumen**, debajo de Cotización, hay una ficha de mercado, cuentas, múltiplos y dividendo. Usa el último informe anual estructurado en SEC EDGAR (no TTM), con fuente y fecha visible; un dato ausente o ambiguo queda en N/D. Las clases múltiples, precios anteriores a la publicación, monedas distintas y denominadores no positivos no se mezclan. El widget oficial de TradingView no alimenta ninguna fórmula.

Con un precio propio en USD y su fecha se habilitan múltiplos en los casos comparables. Un CSV propio de cierres diarios añade apertura/rango, volumen, variación, beta y RSI si tiene cobertura suficiente. La ficha ofrece la cabecera y requiere únicamente datos con permiso de uso, ajustados por splits y sin reinvertir dividendos. Ni el archivo ni el precio se guardan de forma persistente ni pasan al motor DCF. No se predice la fecha de próximos resultados.

El escenario de crecimiento del BPA extrapola el CAGR histórico de dos intervalos comparables de un mismo documento y no es consenso. Para el valor razonable, fija explícitamente un escenario por acción válido desde el Valorador DCF; se muestra solo en esa sesión, para el mismo ticker y moneda. La diferencia frente al precio requiere un precio de la misma moneda del corte o de hasta siete días antes. Estas estimaciones quedan separadas de los datos publicados.

## Mesa de análisis

La pestaña «Mesa de análisis» ofrece búsqueda de empresas, cuentas oficiales, simulación por escenarios, comparables e informes. Es independiente del motor DCF: las dos pestañas no comparten supuestos ni resultados. El informe manual no envía solicitudes a asistentes externos. La síntesis IA opcional viene apagada. Las listas y escenarios se guardan en el navegador cuando su configuración lo permite; no se sincronizan entre dispositivos. Algunas consultas de datos públicos pasan por relés externos y pueden fallar temporalmente. Las noticias sobre una empresa se abren en TradingView; «Contexto y macro» también muestra comunicados económicos oficiales. En el panel opcional «Cotizaciones y gráficos» puedes ver el widget oficial o consultar privadamente con tu clave; la aplicación no extrae ni copia datos del widget. Los comparables basados en cuentas SEC siguen disponibles; los múltiplos automáticos de mercado no están incluidos.

### Ficha de empresa y estados financieros

La Mesa abre con un buscador por nombre o ticker. Elige una empresa para ver su ficha, gráfico oficial de TradingView, métricas SEC, evolución financiera y documentos recientes. La ficha enlaza al texto oficial del negocio y sus riesgos; no los infiere. Las cifras de la ficha son anuales y en moneda de origen.

- **Comparables**: elige el ejercicio, ratio y segundo emisor. El emparejamiento automático usa cierres anuales separados por hasta 120 días; los cierres más alejados elegidos a mano no se mezclan en el gráfico. Un SIC común no garantiza comparabilidad. No hay múltiplos bursátiles automáticos.
- **Escenarios e informe**: modifica crecimiento, costes, circulante, dividendos, tipos y valoración por acción. El modelo utiliza solo una base conciliada de EDGAR, anual o TTM calculada como cierre anual más acumulado reciente menos el acumulado comparable. No anualiza trimestres. El escenario y la descarga HTML o impresión/guardado como PDF se generan en el navegador. Se pueden añadir al informe tablas oficiales de ingresos, segmentos o deuda si EDGAR ofrece una presentación compatible. La base IFRS de emisores 20-F es histórica anual; los 6-K pueden incluir resultados más recientes.
- **Seguimiento**: guarda emisores en su ficha y comprueba manualmente las nuevas presentaciones SEC. No hay alertas, sincronización ni vigilancia en segundo plano.

**Herramientas de análisis** conserva la versión anterior durante la transición, incluidos el informe profundo, lectura de pérdidas, importación europea y demás módulos especializados. Los gráficos, macro y consulta con clave propia siguen en **Mercados**.

**Líneas de negocio.** La ficha incluye datos revisados de Virco, Apple, Microsoft y Ferrari: ventas por línea o segmento cuando se publican, concentración de clientes y acuerdos con sus fuentes. Los periodos pueden diferir y se indican junto a cada dato. Para otros emisores aparece un aviso de falta de datos verificados. No usa IA ni alimenta el DCF.

**Estados contables** abre primero la tabla literal de resultados, balance o flujos de caja de cada uno de hasta diez cierres anuales. Mantiene los rótulos, fechas, signos, unidades y partidas de la publicación, sin reconstruir el balance desde etiquetas estándar. Enlaza al informe completo y, cuando se identifica, a su enmienda. Si EDGAR no facilita la tabla compatible en su índice, sigue disponible el informe original. La vista usa `SEC_CONTACT_EMAIL` en el servidor para consultar EDGAR directamente; si no está disponible, puede usar los relés públicos ya presentes en la Mesa. Las consultas están acotadas y solo se cachean datos públicos de la SEC.

El selector **Anual / Trimestral** conserva la vista anual y añade hasta ocho cierres intermedios disponibles. Para 10-Q muestra las tablas literales y enlaza las enmiendas. Las columnas conservan sus periodos: resultados de tres meses cuando figuran, balance al cierre y flujos del periodo publicado, normalmente acumulados. Los anexos 8-K o 6-K verificados que no se reproducen se abren en la fuente original. No se reconstruyen trimestres ni se cambian los ratios anuales o el DCF.

#### Vista histórica en las herramientas originales

Desde **Mesa de análisis → Explorar empresas**, selecciona una empresa y abre **Estados financieros**. La vista independiente compara hasta diez cierres anuales originales, sin trimestres anualizados ni proyecciones. Incluye resultados, balance y flujos, evolución de ingresos y márgenes bruto, operativo, neto y de flujo de caja libre cuando existan partidas compatibles. Los datos proceden de [SEC EDGAR y Company Facts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) (US GAAP o IFRS con etiquetas compatibles, conservando la moneda). `N/D` indica que no hay un dato comparable verificado; no se sustituye por cero. Los márgenes se calculan con el mismo cierre, moneda y periodo. El flujo libre es flujo de explotación menos compras de inmovilizado material. La variación anual solo aparece para periodos consecutivos con la misma etiqueta de ingresos y moneda.

**Estados originales de cada ejercicio** abre la tabla publicada en EDGAR (10-K, 20-F o 40-F), manteniendo las partidas y unidades tal como aparecen en el informe, incluidos los rótulos del emisor. Si EDGAR no identifica una tabla sin ambigüedad o no se puede abrir en la Mesa, queda disponible el enlace directo al informe anual. Algunas consultas públicas usan los relés ya presentes en la Mesa si EDGAR no habilita el acceso directo desde el navegador; no se envían claves ni datos del visitante. Los estados no cambian los valores usados por el simulador, el DCF ni la consulta con clave propia.

### Apartados del menú de la Mesa

En **Mesa de análisis**, abre **Abrir menú de análisis** si la barra lateral de la Mesa está plegada. Los apartados **Índices**, **Bonos**, **Divisas**, **Materias primas** y **Mercado monetario** incluyen gráficos oficiales de TradingView. El rendimiento del bono en porcentaje no se mezcla con el precio de un ETF; SOFR, letras a 3 meses, IORB y €STR no son la misma tasa. Las referencias CFD se indican como tales y el proveedor puede publicar los datos con retraso.

**Contexto y macro** añade tipos de EE. UU. y la zona euro, inflación interanual y PIB real interanual de EE. UU. y la zona euro, y comunicados oficiales del [BCE](https://www.ecb.europa.eu/home/html/rss.en.html) y la [Reserva Federal](https://www.federalreserve.gov/feeds/feeds.htm). En **Bonos** y **Contexto y macro** hay una curva nominal diaria de EE. UU. en porcentaje, con 11 plazos, fecha y comparación opcional. Se prefiere [FRED](https://fred.stlouisfed.org/categories/115) si tiene una observación completa tan reciente como la del [Tesoro de EE. UU.](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed); cada comparación se hace con una sola fuente y todos los plazos de cada curva corresponden a la fecha indicada. No es tiempo real. Si faltan datos, no se mezclan días ni se inventan plazos. La caché breve de esas fuentes públicas es independiente del valorador, la Mesa de empresas y la consulta con clave propia.

### Cotizaciones y gráficos (opcional)

En la pestaña **Mesa de análisis**, abre **Cotizaciones y gráficos**. El [widget oficial de TradingView](https://www.tradingview.com/widget-docs/widgets/charts/symbol-overview/) muestra gráficos con su marca, sin clave, para acciones y ETF, materias primas (oro, WTI y Brent), renta fija (rendimientos soberanos publicados vía FRED, EE. UU. diario y España mensual, y precio del ETF TLT), divisas y cripto. La vista «Mapas y tabla» ofrece el mapa bursátil agrupado por sector (S&P 500 inicialmente), el mapa cripto y una tabla de cruces de divisas. El navegador conecta con TradingView solo cuando pulsas **Mostrar gráfico de TradingView** o **Mostrar mapa o tabla de TradingView**; disponibilidad y retraso dependen del mercado. Este panel no extrae cifras del widget ni alimenta el DCF.

En **Mi clave de Massive**, usa exclusivamente tu propia clave y los datos que tu plan permita para uso individual ([Massive, sección 7](https://massive.com/legal/individuals-terms-of-service) y [licencia de datos, sección 5](https://massive.com/legal/market-data-terms-of-service)). La consulta sale directamente del navegador a `api.massive.com` con autorización en cabecera, en un frame separado de TradingView. No pasa por el servidor de Streamlit, no se comparte ni usa caché, y se borra el campo al consultar. Si tu plan da acceso a cierres, se muestra el último previo a la sesión en curso con su fecha; la opción «última operación» necesita permiso para ese dato y puede llevar retraso. [Comprueba tu plan y las condiciones de tiempo real](https://massive.com/knowledge-base/article/what-are-the-different-massive-subscriptions-i-can-use). No hace falta pagar para usar el widget ni para seguir valorando con precio manual. Ninguna de estas funciones modifica la entrada manual, el CSV, el cálculo de WACC ni las regresiones.

### Módulo heredado con Anthropic (configuración opcional)

Este apartado documenta una opción de instalación, distinta de Groq y del informe preparado. Si se habilita y se pide una síntesis, el servidor envía a Anthropic hechos públicos de SEC y FRED, con sus valores, periodos y descripciones. Su almacenamiento auxiliar de cuota y caché usa un identificador de sesión, huellas del paquete público y selecciones validadas.

El informe manual y su exportación siguen funcionando sin cuenta ni clave. Esta opción está apagada por defecto, no llama a Anthropic al cargar la página y no cambia el DCF. Cuando se activa, cada visitante elige un ticker SEC y pulsa **Generar síntesis con IA** en la Mesa. El servidor consulta EDGAR (cuentas US-GAAP en USD) y FRED (GS10 mensual, contexto macro general), y envía a Claude Haiku 5.5 solo un conjunto acotado de hechos públicos. La IA elige el orden y la presentación de los hechos; Python inserta cifras, fechas, enlaces oficiales y `N/D`. No usa web, cotizaciones, archivos aportados ni escenarios del visitante. El desglose por segmentos y las previsiones no extraídas quedan en `N/D`; consulta también el informe manual.

Para activarla, configura un workspace dedicado en [Anthropic](https://platform.claude.com/spending/spend-limits), con el tope de gasto de tu elección, y un almacén persistente [Upstash Redis REST](https://upstash.com/docs/redis/features/restapi). El almacén es obligatorio en la edición alojada: los límites globales deben sobrevivir al reinicio de Streamlit. Guarda las credenciales solo en **Settings → Secrets** de la app (o en `.streamlit/secrets.toml` local excluido de Git). Usa el token REST con permisos de escritura y conserva el `SEC_CONTACT_EMAIL` que ya requiere EDGAR:

```toml
REPORT_AI_ENABLED = true
ANTHROPIC_API_KEY = "<clave del workspace de Anthropic>"
REPORT_REDIS_URL = "https://<tu-base>.upstash.io"
REPORT_REDIS_TOKEN = "<token REST de escritura>"
```

No pegues claves en mensajes, archivos públicos, commits o capturas. Para desactivar la función pon `REPORT_AI_ENABLED = false`. El almacén guarda durante 24 horas solo selecciones validadas de hechos públicos; también lleva los límites (dos informes nuevos por sesión y día UTC, veinte nuevos al día en toda la app, y quinientos al mes). Una respuesta en caché no consume otra llamada. Un intento que falla cuenta en el límite; no se repite ni se cambia de proveedor automáticamente. Si falta una clave, se alcanza el límite, fallan las fuentes o el modelo no devuelve una selección válida, el informe manual sigue disponible.

### Lecturas preparadas de Apple y Ferrari

Los diez apartados distinguen cifras publicadas, explicaciones o guía de la dirección, prensa, análisis individual y estudios con apoyo del emisor. Cada cifra va con periodo y enlace; la falta de un consenso verificable se indica como N/D. El contexto reciente pierde vigencia tras 90 días, mientras que las cuentas históricas conservan su fecha. El informe preparado reutiliza las lecturas revisadas y el paquete de cuentas públicas; su presentación se guarda en caché. No contacta con un proveedor de IA al abrirlo. El informe manual, el simulador y el DCF siguen independientes.

### Cobertura de las secciones de investigación

- **Bonos y deuda:** en «Ratios y comparables», el botón de la nota contrasta importes, tipos y vencimientos del 10-K anual. Lee formatos compatibles y deja N/D cuando el documento no permite conciliar el dato. No es el rendimiento de mercado ni el coste de refinanciar.
- **Rating y divisas:** instantáneas de rating corporativo con fecha y fuente. Los efectos de un dólar ±10 % y la deuda por moneda solo aparecen si hay una publicación contrastada para ese emisor y fecha; no se deducen de la geografía de las ventas.
- **Auditoría y acciones:** avisos SEC de Item 4.01, lectura del apartado y enlaces al anexo cuando se identifican, consulta del Item 9 del 10-K activo y movimientos de acciones del mismo ejercicio por etiquetas compatibles. No se atribuye causalidad a todos los cambios de acciones diluidas.
- **Cobertura internacional:** el catálogo ESEF y los enlaces oficiales no garantizan cobertura. El importador admite los formatos y tamaños indicados en pantalla. Para informes grandes, CNMV y FCA pueden requerir descarga manual desde el registro original. La lista de seguimiento se consulta a mano; no hay avisos en segundo plano.

## Aviso legal

Herramienta educativa e informativa. La app no evalúa tu situación financiera, tus objetivos ni tu tolerancia al riesgo. El valor por acción, la diferencia frente al precio de referencia y los escenarios son estimaciones ilustrativas que dependen de la fecha de corte, los datos y los supuestos indicados. No se presentan como precios objetivo, instrucciones de compra o venta ni garantías de rentabilidad. Invertir implica riesgo, incluida la pérdida total del capital invertido. Comprueba las fuentes y no uses la herramienta como única base de una decisión de inversión.

El Valorador usa cuentas de SEC EDGAR, series macroeconómicas de FRED y estadísticas derivadas de los factores de Kenneth French. La Mesa identifica sus fuentes externas y separa cifras publicadas, guía de la dirección, prensa, opiniones y estudios. Las cotizaciones y noticias de los widgets de TradingView pueden llevar retraso y no alimentan el cálculo del DCF. N/D significa que falta un dato verificable o comparable, no cero.

El modelo APT usa `BAA10Y` vía FRED como insumo estadístico, sin mostrar ni redistribuir la serie original. Los factores de la biblioteca de Kenneth French se usan para calcular estadísticas y gráficos educativos, no se redistribuyen. Las fuentes pueden tener retrasos o límites de consulta; reintenta o pulsa «Actualizar datos de las fuentes». El panel opcional de mercado es independiente del motor DCF.

## Pruebas financieras del motor DCF

Valores sintéticos en unidades monetarias y acciones (tasas en decimales). No proceden de `dcf_engine.py`.

- Perpetuidad plana: el descuento de cinco flujos de 100 más una perpetuidad de 100 iniciada en el sexto año es algebraicamente igual a 100 / r hoy. Para FCFF, sumar caja y restar deuda antes de dividir por acciones. Para FCFE, caja y deuda de la fila son deliberadamente grandes e irrelevantes. Si el puente da patrimonio negativo con Gordon válido, el valor por acción de esta presentación se acota a cero, con advertencia y patrimonio sin acotar trazable.
- g terminal −2 %: los cinco primeros flujos siguen a 100. VT5 = (100 × 0,98) / (0,08 − (−0,02)) = 980. PV explícito = (100 / 0,08) × (1 − 1/1,08⁵); EV = PV explícito + 980 / 1,08⁵; patrimonio = EV + 25 − 100. CSV redondeado al rango de precisión de doble flotante.

Los números tienen tolerancias absolutas y relativas en los tests. No son precios o valoraciones de ningún emisor.

Ejecuta `python -m pytest test_dcf_engine.py -q` en el entorno de pruebas con `pytest` instalado. Los resultados inválidos usan códigos tipados y valores nulos en `valuation_snapshot`; la sensibilidad conserva celdas N/D sin convertirlas en cero.

### Fecha de corte y CFO − CapEx en el DCF

El DCF filtra hechos SEC por fecha de publicación (día de Nueva York). Precio, capitalización, históricos y factores admitidos en USD solo se usan con cuentas verificadas en USD. No hay conversión implícita. Con otra moneda, el modo manual usa la moneda de las cuentas y deja en N/D las tasas automáticas y comparaciones de precio. Si no se verifica la moneda, USD queda solo como unidad de un caso manual, sin cotización ni capitalización. Los flujos descriptivos y el balance se anclan a un mismo cierre. El TTM de un 10-Q se calcula como FY + YTD fiscal actual − YTD fiscal comparable del año anterior, con mismas etiquetas, unidad y duraciones comparables. Si falta un dato decisivo, se muestra el último FY coherente o N/D, sin anualizar trimestres. Consulta las partidas y documentos en «Periodo contable y procedencia SEC». CFO − CapEx no se asigna como FCFF ni FCFE. El CapEx descriptivo depende de la etiqueta SEC mostrada. Cuando recoge compras de inmovilizado material, no descuenta los intangibles publicados por separado ni mide toda la inversión; por ejemplo, el 20-F FY 2025 de Ferrari distingue ambas líneas.

Al aportar un precio, indica una fecha no posterior al corte. El precio no es necesario para estimar un valor intrínseco con tasa manual. Las tasas automáticas conservan su flujo para el corte actual; en fechas pasadas no usan factores publicados posteriormente. El modo manual sigue disponible. Ferrari se prueba sobre su 20-F y no habilita automáticamente el DCF para emisores IFRS.

`python -m pytest test_dcf_sec_period.py -q` comprueba las instantáneas SEC reducidas de Apple y Ferrari, las fechas, el TTM, su política de ausencias y el CAGR. `test_dcf_sec_period_fixtures.json` conserva enlaces a API SEC para reproducir el origen.

### Copiloto de inversión en la Mesa (opcional)

En **Modelo de negocio**, **Evolución financiera**, **Riesgos** y **Contexto reciente**, abre «IA opcional». Si está disponible la beta pública, pulsa el botón sin clave. «Usar IA con mi clave Groq» sigue disponible como opción. En **Escenarios e informe**, el informe manual se conserva y puedes pedir aparte el informe de inversión con fuentes, seis bloques y 21 apartados. Las explicaciones opcionales de variables y ratios no reciben los datos de tu sesión. Ninguna de estas ayudas cambia una fórmula, tabla o gráfico.

**Ficha e informe, en ambos modos.** Al generar, enviamos a Groq textos, categorías, periodos e identificadores de evidencia pública relativos a la ficha elegida. La IA selecciona u ordena referencias; la app muestra las cifras y los enlaces registrados. No enviamos tu precio, CSV, supuestos ni resultados del DCF en esta consulta. Contrasta el resultado con los originales.

**Con clave propia.** Tu navegador envía tu clave directamente a Groq en la autorización de la consulta; no pasa por el servidor de la Mesa. El campo se vacía al consultar. Consulta la [Política de datos de Groq](https://console.groq.com/docs/your-data). GPT-OSS 20B selecciona evidencia para la ficha y explicaciones; GPT-OSS 120B hace la selección para el informe. La aplicación agrega las referencias obligatorias y renderiza texto fijo, fechas, importes, carencias y fuentes; no publica la prosa o los enlaces que genere un modelo. Las pruebas gratuitas no garantizan disponibilidad ni los límites de tu cuenta. Usa las fuentes y las cifras originales, y no pegues datos privados.

Datos: cuentas, fechas de publicación y, cuando están disponibles, fragmentos acotados de informes oficiales. Hay contexto complementario documentado para Apple y Ferrari; no se infieren competidores, tamaño de mercado, valoración, consenso ni impactos no respaldados. La comprobación de fragmentos es optativa, usa el SEC_CONTACT_EMAIL ya configurado para EDGAR y no envía documentos a un proxy. Si algo no se puede verificar quedan N/D o los enlaces originales. Para desactivar el componente en una instalación, configura `MESA_GROQ_BYOK_ENABLED=false` en el entorno; el visitante debe activarlo siempre aunque el componente esté disponible.
**Patrimonio común (DCF).** En FCFF el EV se puede ver aunque el puente no esté conciliado; el patrimonio queda en N/D. Introduce las partidas del mismo cierre y su fecha de disponibilidad. Caja excedentaria y otros activos no operativos se suman; las reclamaciones se restan. Revisa si los pagos por arrendamiento ya se reflejan en FCFF o si su pasivo está separado o incluido en la deuda. Caja y deuda de SEC son referencias para revisión, no importes trasladados sin comprobar al puente. Cero, no aplica confirmado y N/D son estados distintos. En FCFE no se aplica el puente.

**Base por acción.** Introduce acciones diluidas puntuales con su fecha, disponibilidad y clase revisada, o selecciona expresamente básicas SEC provisionales si hay un conteo disponible. El promedio diluido del BPA no se usa como denominador. El modo provisional advierte de dilución no medida y no presume equivalencia entre clases; para emisores con varios símbolos no se selecciona automáticamente una clase.

Como referencia contrastada, en el 10-K FY2026 de Apple el conteo básico del cierre más todas las RSU brutas publicadas se puede ensayar al mismo cierre y solo tras aceptar esa hipótesis; no es un recuento completo de dilución ni usa la portada de octubre. La nota SEC distingue saldos operativo y financiero fuera de la deuda publicada. Revisa qué pagos ya están en FCFF y no vuelvas a restar un saldo que incluiste en otra partida. Los casos no cubiertos por estas notas mantienen la revisión manual, no un supuesto cero.


Para activar la beta pública en una instalación, usa una clave Groq de una organización Free y un almacén [Upstash Redis REST](https://upstash.com/docs/redis/features/restapi) persistente. En **Settings → Secrets** añade la sección `[mesa_groq_public]` con `enabled = true`, `key`, `redis_url` y `redis_token` (token REST de escritura). Mantén `SEC_CONTACT_EMAIL` y los demás secretos existentes. No publiques valores en GitHub ni en el cliente. Para apagarla, cambia `enabled` a `false`. No hay alternativa automática de pago ni se reintenta un 429.

La beta está dirigida a mayores de 18 años. El servidor usa la clave de la app. Para aplicar la cuota, la app envía a Upstash un identificador aleatorio de sesión y datos del control de intentos. Upstash no recibe el contenido que se envía a Groq. Upstash guarda durante un máximo de 48 horas contadores con un identificador aleatorio de sesión, nunca el correo, la IP, hipótesis DCF ni textos de las consultas. El tope de 30 intentos diarios (UTC) es compartido y atómico; el máximo de tres es por sesión, no identifica a una persona. Los intentos de proveedor fallidos también cuentan. Si no se puede confirmar una reserva, se conserva la Mesa manual y no se llama al modelo.

**Piloto de fuentes externas (AAPL y RACE).** «Contexto reciente» y el apartado 7 del informe opcional separan datos publicados, guía de la dirección y enlaces a cobertura o notas de analistas con fecha y periodo. La selección es revisada y caduca tras 90 días; no es un canal en tiempo real. Ni una republicación del mismo comunicado ni la opinión de una sola casa cuentan como consenso. No se extraen artículos o bases privadas de terceros ni se reproducen precios objetivo, tablas de consenso o citas editoriales. Sin un original publicable con fecha, periodo y método comprobados, consenso N/D. No cambia el cálculo, el informe manual ni la política de cuota.

**Ficha revisada sin clic (piloto AAPL/RACE).** Los diez apartados incluyen una lectura propia, alcance, enlaces originales y límites. Los gráficos de mezcla comparan dos periodos de igual duración en la moneda publicada; las series históricas, tablas y controles SEC siguen en su lugar. El informe preparado está abierto por defecto en «Escenarios e informe» y conserva seis bloques, 21 apartados, estados por ejercicio y la opción de imprimir o guardar PDF. No modifica el informe manual. Las fuentes de actualidad solo aparecen si preceden al corte y no superan su ventana de 90 días. La caché local de la app se invalida por contenido (emisor, corte, evidencia, estructura y fuentes); no guarda resultados en Redis ni gasta cuota al abrir la ficha. La consulta opcional con clave propia sigue separada. Fuera de los dos emisores no se presume esta cobertura.

**Ratios básicos SEC.** Resumen, Evolución financiera, Estados contables y Calidad incluyen márgenes, caja sobre ventas o EBIT, inversión sobre ventas, liquidez cuando las etiquetas lo permiten y ratios de balance. Cada grupo identifica el ejercicio, la fórmula y el documento original. En Estados contables usa el año elegido. N/D cuando falta un dato compatible; no hay cotizaciones ni múltiplos de mercado añadidos. Comparable SEC mantiene su selector y tabla originales. No se llama a IA para calcular ratios.
