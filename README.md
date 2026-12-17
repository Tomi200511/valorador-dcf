# Valoración DCF Cuantitativa (CAPM | APT | Fama-French 5F)

Aplicación modular en Python y Streamlit para valorar acciones cotizadas mediante Descuento de Flujos de Caja (DCF), comparando el coste del capital propio ($K_e$) y el WACC bajo tres enfoques:

1. **CAPM**: regresión OLS de excesos de retorno ($R_i - R_f$) frente al S&P 500 ($R_m - R_f$).
2. **APT (Macroeconómico)**: regresión OLS múltiple frente a sorpresas macroeconómicas descargadas de FRED (`CPIAUCSL`, `T10Y2Y`, `INDPRO`, `BAA10Y`).
3. **Fama-French 5 Factores**: regresión OLS múltiple contra `Mkt-RF`, `SMB`, `HML`, `RMW` y `CMA` desde Kenneth French Data Library.

## Estructura del Proyecto

```text
dcf_valoracion/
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
