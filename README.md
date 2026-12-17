# Valoración DCF Cuantitativa (CAPM | APT | Fama-French 5F)

Aplicación modular en Python y Streamlit para valorar acciones cotizadas mediante Descuento de Flujos de Caja (DCF), comparando el coste del capital propio ($K_e$) y el WACC bajo tres enfoques:

1. **CAPM**: regresión OLS de excesos de retorno ($R_i - R_f$) frente al S&P 500 ($R_m - R_f$).
2. **APT (Macroeconómico)**: regresión OLS múltiple frente a sorpresas macroeconómicas descargadas de FRED (`CPIAUCSL`, `T10Y2Y`, `INDPRO`, `BAA10Y`).
3. **Fama-French 5 Factores**: regresión OLS múltiple contra `Mkt-RF`, `SMB`, `HML`, `RMW` y `CMA` desde Kenneth French Data Library.

## Estructura del Proyecto

```text
valorador-dcf/
├── requirements.txt      # Dependencias de Python
├── README.md             # Guía de instalación y uso
├── data_loader.py        # Extracción de Yahoo Finance, FRED y Kenneth French
├── discount_models.py    # Regresiones OLS (CAPM, APT, FF5) y cálculo de WACC
├── dcf_engine.py         # Proyección FCF, Valor Terminal Gordon y sensibilidad 2D
└── app.py                # Interfaz interactiva en Streamlit + gráficos Plotly
```

## Instalación y Ejecución

```bash
python -m venv .venv
source .venv/bin/activate   # En Windows: .venv\Scripts\activate

pip install -r requirements.txt
streamlit run app.py
```

## Notas Técnicas

- **Alineación mensual**: las series de Yahoo Finance, FRED y Kenneth French se unifican mediante `PeriodIndex('M')` para evitar desajustes de fechas.
- **Escalado en APT**: los regresores macroeconómicos se escalan por $\sigma_{\text{mkt}} / \sigma_k$ para expresar las betas en una escala comparable a la beta bursátil sin alterar $R^2$, $t$-stats ni $p$-values (se incluye también `Beta_Raw`).
- **Tasa libre de riesgo**: se usa el bono del Tesoro a 10 años (`^TNX`, fallback `GS10` de FRED) para el descuento prospectivo y `RF` mensual de Fama-French para los excesos de retorno históricos.
- **Manejo de errores**: si faltan datos, un ticker tiene FCF negativo o `WACC <= g`, la interfaz muestra avisos claros y permite ajustar manualmente los parámetros desde la barra lateral.

## Mesa de análisis

La pestaña «Mesa de análisis» ofrece búsqueda de empresas, cuentas oficiales, simulación por escenarios, comparables e informes. Es independiente del motor DCF: las dos pestañas no comparten supuestos ni resultados. Esta edición no envía solicitudes a asistentes externos. Las listas y escenarios se guardan en el navegador cuando su configuración lo permite; no se sincronizan entre dispositivos. Algunas consultas de datos públicos pasan por relés externos y pueden fallar temporalmente. Los gráficos y paneles avanzados de TradingView se abren en otra pestaña.

### Cobertura de las secciones de investigación

- **Bonos y deuda:** en «Ratios y comparables», el botón de la nota contrasta importes, tipos y vencimientos del 10-K anual. Lee formatos compatibles y deja N/D cuando el documento no permite conciliar el dato. No es el rendimiento de mercado ni el coste de refinanciar.
- **Rating y divisas:** instantáneas de rating corporativo con fecha y fuente. Los efectos de un dólar ±10 % y la deuda por moneda solo aparecen si hay una publicación contrastada para ese emisor y fecha; no se deducen de la geografía de las ventas.
- **Auditoría y acciones:** avisos SEC de Item 4.01, lectura del apartado y enlaces al anexo cuando se identifican, consulta del Item 9 del 10-K activo y movimientos de acciones del mismo ejercicio por etiquetas compatibles. No se atribuye causalidad a todos los cambios de acciones diluidas.
- **Cobertura internacional:** el catálogo ESEF y los enlaces oficiales no garantizan cobertura. El importador admite los formatos y tamaños indicados en pantalla. Para informes grandes, CNMV y FCA pueden requerir descarga manual desde el registro original. La lista de seguimiento se consulta a mano; no hay avisos en segundo plano.

## Aviso legal

Herramienta de uso exclusivamente educativo e informativo. No constituye asesoramiento financiero ni una recomendación de compra o venta. Los datos públicos del valorador (Yahoo Finance, FRED y Kenneth French) pueden tener retrasos o límites temporales; si ocurre, vuelve a intentarlo o pulsa «Actualizar Datos en Vivo».
