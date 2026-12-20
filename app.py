"""
app.py
------
Aplicación interactiva en Streamlit para valoración DCF comparativa
(CAPM vs APT macroeconómico vs Fama-French 5 Factores).

Ejecución:
    streamlit run app.py
"""

from __future__ import annotations

from dataclasses import replace
import platform
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from build_info import build_fingerprint
from data_loader import (
    CompanyFundamentals,
    MarketBundle,
    VISITOR_MARKET_CURRENCY,
    align_reference_price,
    fetch_company_fundamentals,
    sec_today,
    fetch_market_data,
)
from mercado_inicio import render_market_home
from mesa_view import render_mesa
from visitor_prices import CSV_HEADER, attach_visitor_prices
from finance_ai_help import render_finance_help
from groq_byok_view import ESTIMATION_NOTICE

from dcf_wacc_ui import render_wacc_inputs, render_wacc_provenance
from dcf_equity_ui import CLAIM_LABELS, render_dcf_equity_controls
from dcf_equity import Claim, NumberStatus, ShareQuality

from dcf_engine import (
    DCFError,
    DCFResult,
    FlowType,
    build_comparison_table,
    build_sensitivity_matrix,
    compute_dcf,
)
from discount_models import (
    FF5_COLS,
    FF5_LABELS,
    RegressionSummary,
    estimate_ff5_historical_premia,
    estimate_historical_erp,
    run_apt,
    run_capm,
    run_ff5,
)

# ---------------------------------------------------------------------------
# Configuración de página y utilidades
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Valoración DCF Cuantitativa (CAPM | APT | FF5)",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="auto",
)

APT_SCENARIOS: Dict[str, Dict[str, float]] = {
    "Base (Equilibrio)": {
        "CPI_Inflation_Change": -2.0,
        "Term_Spread_Chg": 1.0,
        "INDPRO_Growth": 2.5,
        "Credit_Spread_Chg": -2.5,
    },
    "Expansión Económica": {
        "CPI_Inflation_Change": -1.0,
        "Term_Spread_Chg": 1.5,
        "INDPRO_Growth": 4.0,
        "Credit_Spread_Chg": -1.5,
    },
    "Estanflación / Tensión": {
        "CPI_Inflation_Change": -4.0,
        "Term_Spread_Chg": -1.0,
        "INDPRO_Growth": 1.0,
        "Credit_Spread_Chg": -4.5,
    },
    "Aterrizaje Suave": {
        "CPI_Inflation_Change": -1.5,
        "Term_Spread_Chg": 0.5,
        "INDPRO_Growth": 2.0,
        "Credit_Spread_Chg": -2.0,
    },
}

MODEL_COLORS = {
    "CAPM": "#2563EB",
    "APT (Macro)": "#7C3AED",
    "Fama-French 5F": "#059669",
}


def _clamp(value: float, min_val: float, max_val: float) -> float:
    """Evita excepciones de Streamlit cuando los datos reales superan los límites del slider."""
    if not np.isfinite(value):
        return float(min_val)
    return float(max(min_val, min(max_val, value)))


def _currency_symbol(currency: str) -> str:
    return {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}.get(currency, f"{currency} ")


def _fmt_big_number(value: float, symbol: str) -> str:
    if not np.isfinite(value):
        return "N/D"
    abs_val = abs(value)
    sign = "-" if value < 0 else ""
    if abs_val >= 1e12:
        return f"{sign}{symbol}{abs_val / 1e12:,.2f}T"
    if abs_val >= 1e9:
        return f"{sign}{symbol}{abs_val / 1e9:,.2f}B"
    if abs_val >= 1e6:
        return f"{sign}{symbol}{abs_val / 1e6:,.2f}M"
    return f"{sign}{symbol}{abs_val:,.0f}"


@st.cache_data(ttl=3600, show_spinner=False)
def load_all_data(ticker: str, as_of) -> tuple[CompanyFundamentals, MarketBundle]:
    """Caché de 1 hora para que los deslizadores recalculen al instante sin re-descargar APIs."""
    company = fetch_company_fundamentals(ticker, as_of=as_of)
    bundle = fetch_market_data(ticker, include_factors=False)
    return company, bundle


@st.cache_data(ttl=3600, show_spinner=False)
def load_public_factors() -> MarketBundle:
    """Cache only public inputs; no data from the uploaded file participates."""
    return fetch_market_data("", years=5, ff_history_years=20)


def _build_ke_waterfall(reg: RegressionSummary, rf_rate: float) -> go.Figure:
    """Gráfico Waterfall descomponiendo Ke = Rf + sum(beta_k * lambda_k)."""
    labels = ["Rf (T-Bill/10Y)"]
    measures = ["absolute"]
    values = [rf_rate * 100.0]
    texts = [f"{rf_rate * 100.0:.2f}%"]

    for _, row in reg.coeffs_table.iterrows():
        c = float(row["Contribucion_Ke"]) * 100.0
        labels.append(str(row["Factor"]))
        measures.append("relative")
        values.append(c)
        texts.append(f"{c:+.2f}%")

    labels.append("Ke Total")
    measures.append("total")
    values.append(0.0)
    texts.append(f"{reg.ke * 100.0:.2f}%")

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=measures,
            x=labels,
            y=values,
            text=texts,
            textposition="outside",
            connector={"line": {"color": "#94A3B8", "width": 1}},
            increasing={"marker": {"color": "#10B981"}},
            decreasing={"marker": {"color": "#EF4444"}},
            totals={"marker": {"color": MODEL_COLORS.get(reg.model_name, "#1D4ED8")}},
        )
    )
    fig.update_layout(
        title=f"Descomposición del Coste de Capital Propio (Ke) — {reg.model_name}",
        yaxis_title="Porcentaje anual (%)",
        height=370,
        margin=dict(t=45, b=40, l=40, r=20),
        showlegend=False,
    )
    return fig


def _render_regression_detail(reg: RegressionSummary, rf_rate: float, ticker: str) -> None:
    """Renderiza métricas estadísticas, tabla OLS y gráficos de diagnóstico para cada modelo."""
    if not reg.available:
        st.warning(f"Modelo {reg.model_name} no disponible: {reg.error_message}")
        return

    for w in reg.warnings:
        st.warning(w)
    if reg.sample_period and reg.hac_lags is not None:
        first,last = reg.sample_period
        st.caption(f'Muestra mensual: {first} a {last}. Errores estándar HAC/Newey–West, {reg.hac_lags} rezagos; índice de condición {reg.condition_index:.1f}. Rf histórico: {reg.rf_basis}.')

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Ke Anual", f"{reg.ke:.2%}")
    m2.metric("WACC", f"{reg.wacc:.2%}" if np.isfinite(reg.wacc) else "N/D")
    m3.metric("R²", f"{reg.r_squared:.3f}", f"R² ajustado: {reg.adj_r_squared:.3f}", delta_color="off", delta_arrow="off")
    m4.metric("Alpha Anualizada", f"{reg.alpha_annual:+.2%}", f"p={reg.alpha_pvalue:.3f}" if np.isfinite(reg.alpha_pvalue) else "p: N/D", delta_color="off", delta_arrow="off")
    m5.metric("Observaciones (F robusto)", f"{reg.n_obs} m", f"F={reg.f_stat:.2f} (p={reg.f_pvalue:.3f})" if np.isfinite(reg.f_stat) and np.isfinite(reg.f_pvalue) else "F: N/D", delta_color="off", delta_arrow="off")

    st.markdown("#### Exposición a factores (OLS, inferencia HAC) y contribución a Ke")
    display_df = reg.coeffs_table.copy()
    is_apt = reg.model_name == "APT (Macro)"
    cols_to_show = ["Factor", "Beta"] + (["Beta_Raw"] if is_apt else []) + [
        "Std_Err",
        "t_Stat",
        "p_Value",
        "Prima_Anual",
        "Contribucion_Ke",
    ]
    st.dataframe(
        display_df[cols_to_show].style.format(
            {
                "Beta": "{:.4f}",
                "Beta_Raw": "{:.3f}",
                "Std_Err": "{:.4f}",
                "t_Stat": "{:.2f}",
                "p_Value": "{:.4f}",
                "Prima_Anual": "{:+.2%}",
                "Contribucion_Ke": "{:+.2%}",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    c_left, c_right = st.columns(2)
    with c_left:
        st.plotly_chart(_build_ke_waterfall(reg, rf_rate), width="stretch")

    with c_right:
        if reg.model_name == "CAPM" and reg.ols_data is not None:
            df_p = reg.ols_data.copy()
            x_vals = df_p["rm_excess"] * 100.0
            y_vals = df_p["ri_excess"] * 100.0
            beta_val = float(reg.coeffs_table["Beta"].iloc[0])
            alpha_pct = reg.alpha_monthly * 100.0

            x_line = np.linspace(float(x_vals.min()), float(x_vals.max()), 50)
            y_line = alpha_pct + beta_val * x_line

            fig_sc = go.Figure()
            fig_sc.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="markers",
                    name="Retornos mensuales",
                    marker=dict(color="#3B82F6", size=8, opacity=0.75),
                )
            )
            fig_sc.add_trace(
                go.Scatter(
                    x=x_line,
                    y=y_line,
                    mode="lines",
                    name=f"OLS: y = {alpha_pct:+.2f}% + {beta_val:.2f}x",
                    line=dict(color="#DC2626", width=2.5),
                )
            )
            fig_sc.update_layout(
                title=f"Línea Característica (SCL): {ticker} vs S&P 500 Total Return",
                xaxis_title="Exceso del S&P 500 Total Return (Rm - Rf, % mensual)",
                yaxis_title=f"Exceso de retorno {ticker} (Ri - Rf, % mensual)",
                height=370,
                margin=dict(t=45, b=40, l=40, r=20),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_sc, width="stretch")

        elif reg.model_name == "APT (Macro)" and reg.ols_data is not None:
            corr = reg.ols_data.corr()
            fig_corr = go.Figure(
                data=go.Heatmap(
                    z=corr.values,
                    x=corr.columns,
                    y=corr.index,
                    zmin=-1.0,
                    zmax=1.0,
                    colorscale="RdBu_r",
                    text=[[f"{v:.2f}" for v in row] for row in corr.values],
                    texttemplate="%{text}",
                    hoverongaps=False,
                )
            )
            fig_corr.update_layout(
                title="Correlación entre Factores Macro (Multicolinealidad)",
                height=370,
                margin=dict(t=45, b=40, l=40, r=20),
            )
            st.plotly_chart(fig_corr, width="stretch")

        elif reg.model_name == "Fama-French 5F":
            fig_b = go.Figure(
                go.Bar(
                    x=display_df["Beta"],
                    y=display_df["Factor"],
                    orientation="h",
                    marker_color=["#059669" if b >= 0 else "#EF4444" for b in display_df["Beta"]],
                    text=[f"{b:+.2f}" for b in display_df["Beta"]],
                    textposition="outside",
                )
            )
            fig_b.update_layout(
                title="Cargas Factoriales (Betas Fama-French 5F)",
                xaxis_title="Sensibilidad (Beta)",
                height=370,
                margin=dict(t=45, b=40, l=40, r=20),
            )
            st.plotly_chart(fig_b, width="stretch")


# ---------------------------------------------------------------------------
# Interfaz principal y Barra Lateral
# ---------------------------------------------------------------------------

def _render_support_sidebar() -> None:
    st.divider()
    # Apoyo y patrocinio: habilitar solo al configurar una URL real.
    # st.link_button("Apoyar el proyecto", "URL_DE_DONACION")
    # st.link_button("Enlace de afiliado o patrocinio", "URL_DE_AFILIADO")
    # Opcional: activa el componente solo tras revisar el proveedor de anuncios.
    # st.components.v1.html("<!-- HTML/JS del proveedor -->", height=120, scrolling=False)


_visual_theme = Path(__file__).with_name("terminal_ui.css")
if _visual_theme.is_file():
    st.html(_visual_theme)
st.html('''<header class="ic-masthead" aria-label="Investment Copilot">
  <span class="ic-mark" aria-hidden="true">IC</span>
  <div class="ic-name"><strong>Investment Copilot</strong><small>Valorador DCF · Mesa de análisis</small></div>
  <span class="ic-product-note">Análisis fundamental</span>
</header>''')

home_page, dcf_page, mesa_page = st.tabs(
    ["Inicio", "Valorador DCF", "Mesa de análisis"], key="seccion_principal", on_change="rerun"
)


def _render_tool_title() -> None:
    with st.container(key="ic_dcf_heading"):
        st.html('<span class="ic-region-label">Valoración · Flujos descontados</span>')
        st.title("Valorador DCF y Mesa de análisis")
        st.caption("Estimación modular de Ke y WACC mediante **CAPM**, **APT Macroeconómico (FRED)** y **Fama-French 5 Factores**.")

def _render_legal() -> None:
    st.divider()
    st.markdown("**Aviso legal**")
    st.caption('Herramienta educativa e informativa. La app no evalúa tu situación financiera, tus objetivos ni tu tolerancia al riesgo. El valor por acción, la diferencia frente al precio de referencia y los escenarios son estimaciones ilustrativas que dependen de la fecha de corte, los datos y los supuestos indicados. No se presentan como precios objetivo, instrucciones de compra o venta ni garantías de rentabilidad. Invertir implica riesgo, incluida la pérdida total del capital invertido. Comprueba las fuentes y no uses la herramienta como única base de una decisión de inversión.')
    st.caption('El Valorador usa cuentas de SEC EDGAR, series macroeconómicas de FRED y estadísticas derivadas de los factores de Kenneth French. La Mesa identifica sus fuentes externas y separa cifras publicadas, guía de la dirección, prensa, opiniones y estudios. Las cotizaciones y noticias de los widgets de TradingView pueden llevar retraso y no alimentan el cálculo del DCF. N/D significa que falta un dato verificable o comparable, no cero.')


if home_page.open:
    with home_page:
        render_market_home()
        _render_legal()
    st.stop()

if mesa_page.open:
    with mesa_page:
        render_mesa()
        _render_legal()
    with st.sidebar:
        _render_support_sidebar()
    st.stop()

with dcf_page:
    _render_tool_title()
    _render_legal()
    with st.sidebar:
        st.header("1. Selección de Activo")
        ticker_input = st.text_input("Ticker bursátil", value="AAPL").strip().upper()
        today=sec_today()
        as_of=st.date_input("Fecha de corte SEC (Nueva York)", value=today, max_value=today, key="dcf_valuation_as_of",
                            help="Solo se usan presentaciones SEC disponibles hasta el cierre de esa fecha. Sin hora de publicación, no se infiere disponibilidad intradía.")
        if st.button("Actualizar datos de las fuentes", width="stretch"):
            load_all_data.clear()
            load_public_factors.clear()

    if not ticker_input:
        st.info("Introduce un ticker válido en la barra lateral para comenzar.")
        with st.sidebar:
            _render_support_sidebar()
        st.stop()

    try:
        with st.spinner(f"Consultando cuentas SEC para {ticker_input}..."):
            company, bundle = load_all_data(ticker_input, as_of)
    except Exception as exc:
        st.error(f"Error al cargar los datos para **{ticker_input}**: {exc}")
        with st.sidebar:
            _render_support_sidebar()
        st.stop()

    sym = _currency_symbol(company.currency)
    usd_market_allowed = company.reporting_currency == VISITOR_MARKET_CURRENCY
    currency_block = None
    if usd_market_allowed:
        st.info(
            "**Cotizaciones no incluidas por licencia.** Introduce un precio en USD si quieres comparar con el valor "
            "intrínseco. El DCF con tasa manual funciona sin cotizaciones. Para ajustar CAPM, APT y Fama-French, añade un CSV propio; "
            "para aplicar el WACC estimado, completa también las entradas de capital, deuda y Kd."
        )
    else:
        reason = (f'Las cuentas seleccionadas están en {company.reporting_currency} y los datos de mercado admitidos en USD.'
                  if company.reporting_currency else 'La moneda de las cuentas no se ha verificado al corte. USD es solo la unidad del ejemplo manual.')
        currency_block = (f'{reason} Sin conversión verificable no se aplica el precio de referencia ni se calculan tasas automáticas. '
                          f'Puedes introducir flujos y una tasa manual coherentes en {company.currency}.')
        st.warning(currency_block)
    with st.expander("Añadir mi precio e histórico", expanded=True):
        price_columns = st.columns(3)
        with price_columns[0]:
            manual_price = st.number_input("Precio de referencia aportado (USD)", min_value=0.01, value=None, step=0.01, key=f"price_{ticker_input}", disabled=not usd_market_allowed)
        with price_columns[1]:
            manual_price_date=st.date_input("Fecha del precio aportado", value=None, key=f"price_date_{ticker_input}",
                                          help="Necesaria junto al precio para compararlo. No puede ser posterior al corte SEC.", disabled=not usd_market_allowed)
        with price_columns[2]:
            estimate_cap = st.number_input("Capitalización de referencia (millones USD, opcional)", min_value=0.01, value=None, step=100.0,
                                          key=f"marketcap_{ticker_input}_{as_of}", help="Si no la introduces, se puede estimar con tu precio fechado y el último conteo básico SEC disponible. Sus fechas se muestran por separado.", disabled=not usd_market_allowed)
        csv_allowed = usd_market_allowed and bool(company.listing_exchange)
        st.caption(f'CSV: `{CSV_HEADER}`. Usa fechas AAAA-MM-DD y **niveles**, no porcentajes. Incluye el último cierre real de cada mes completo. Para 60 retornos se necesitan 61 cierres consecutivos.')
        st.caption('Ambas series deben estar en USD y reflejar dividendos brutos reinvertidos; la acción también debe estar ajustada por splits. Usa el S&P 500 Total Return, no el S&P 500 de precio ni un ETF. La app comprueba el calendario, pero no puede certificar el origen ni el ajuste del archivo.')
        if usd_market_allowed and not company.listing_exchange:
            st.info('No se pudo verificar un único mercado de cotización NYSE/Nasdaq para este ticker. El DCF manual sigue disponible.')
        st.download_button('Descargar cabecera CSV',CSV_HEADER+'\n',file_name='plantilla-retorno-total.csv',mime='text/csv',disabled=not csv_allowed)
        approved_csv = st.checkbox('Tengo derecho a usar estas series en la herramienta', key=f"rights_{ticker_input}", disabled=not csv_allowed)
        total_return_confirmed = st.checkbox('Confirmo que las dos series son niveles USD de retorno total bruto', key=f'tr_basis_{ticker_input}', disabled=not csv_allowed)
        price_csv = st.file_uploader("Histórico propio (CSV)", type=["csv"], max_upload_size=1, disabled=not csv_allowed or not approved_csv or not total_return_confirmed, key=f"csv_{ticker_input}")
        if csv_allowed and approved_csv and total_return_confirmed and price_csv is not None:
            try:
                bundle = attach_visitor_prices(bundle, price_csv.getvalue(), ticker_input, security_exchange=company.listing_exchange,
                                               as_of=as_of,total_return_confirmed=total_return_confirmed)
                if as_of==today:
                    with st.spinner("Consultando factores macro y Fama-French para los modelos…"):
                        factor_bundle = load_public_factors()
                    bundle = replace(bundle, fred_macro=factor_bundle.fred_macro, fred_gs10=factor_bundle.fred_gs10,
                                     ff5_factors=factor_bundle.ff5_factors,
                                     status={**bundle.status, **factor_bundle.status}, warnings=factor_bundle.warnings)
                    st.success("Histórico válido para esta sesión. Los modelos verifican las observaciones que coinciden con sus factores.")
                else:
                    # No verified point-in-time factor vintages for an historical DCF cutoff.
                    bundle=replace(bundle,stock_returns=bundle.stock_returns.iloc[:0],market_returns=bundle.market_returns.iloc[:0],
                                   stock_prices_norm=bundle.stock_prices_norm.iloc[:0])
                    st.info("Corte histórico: no se usan el CSV ni factores actuales para estimar tasas retrospectivas. El DCF manual sigue disponible.")
            except (ValueError, TypeError, UnicodeError, pd.errors.ParserError) as exc:
                st.error(f"CSV no utilizado: {exc}")
        st.caption("Tu precio y tu CSV se usan en tu sesión; no se guardan en la caché compartida ni se ofrecen a otros visitantes.")
    quote=align_reference_price(manual_price, manual_price_date, as_of=as_of, shares=company.market_shares,
                                shares_date=company.market_shares_date, shares_filed=company.market_shares_filed,
                                manual_cap=float(estimate_cap)*1e6 if estimate_cap is not None else None,
                                reporting_currency=company.reporting_currency)
    if quote.issue=='PRICE_DATE_INVALID':
        st.warning("El precio aportado no se usa: falta una fecha válida anterior o igual al corte. El valor intrínseco manual puede calcularse sin precio.")
    company=replace(company,current_price=quote.price if quote.price is not None else 0.,
                    market_cap=quote.market_cap if quote.market_cap is not None else np.nan,
                    reference_price_date=quote.price_date)
    if quote.cap_source=='manual_price_times_last_sec_basic':
        st.caption(f"Capitalización estimada: precio manual de {quote.price_date} × acciones básicas SEC de {company.market_shares_date} (publicadas {company.market_shares_filed}).")
    elif quote.cap_source=='manual_at_cutoff':
        st.caption(f"Capitalización introducida por ti como supuesto al corte {as_of}.")

    with st.sidebar:
        # --- 2. Sobrescritura de parámetros financieros ---
        with st.expander("2. Parámetros financieros (Rf y flujo histórico)", expanded=False):
            rf_pct = st.number_input(
                f"Tasa libre de riesgo Rf (%) [{company.rf_source}]",
                min_value=0.0,
                max_value=15.0,
                value=round(_clamp(company.rf_rate * 100.0, 0.0, 15.0), 2),
                step=0.05, disabled=not usd_market_allowed,
            )
            if np.isfinite(company.fcf_base):
                st.caption(f'CFO − CapEx SEC mapeado ({company.sec_period.selected.mode}, cierre {company.sec_period.selected.end}): {company.fcf_base / 1e6:,.2f} M {company.currency}. No es una base automática FCFF ni FCFE.')

        rf_used = rf_pct / 100.0
        wacc_inputs, wacc_meta = render_wacc_inputs(company, quote, as_of, usd_market_allowed)
        # --- 3. Proyección de FCF y Valor Terminal ---
        st.header("3. Proyección DCF (5 años)")
        flow_type = st.radio('Flujo que vas a descontar', list(FlowType), index=0,
                             format_func=lambda f: 'FCFF empresarial · WACC' if f is FlowType.FCFF else 'FCFE del accionista · Ke')
        if flow_type is FlowType.FCFF:
            st.caption('FCFF = EBIT × (1 − T) + depreciación y amortización − CapEx − aumento del circulante operativo. Se obtiene EV antes de caja y deuda.')
        else:
            st.caption('FCFE = CFO − CapEx + deuda neta emitida, siempre que CFO ya incluya el interés pertinente. El resultado es patrimonio: no se añade caja ni se vuelve a restar deuda.')
        share_basis,share_label,bridge_ctx=render_dcf_equity_controls(company,as_of,flow_type is FlowType.FCFF)
        company=replace(company,diluted_shares=share_basis.count if share_basis.count is not None else np.nan)
        fcf_base_m = st.number_input(f'Base {flow_type.value} (M {company.currency})', value=None, step=100.0,
                                      key=f'dcf_base_{ticker_input}_{flow_type.value}',
                                      help='Introduce una cifra coherente con el método elegido. La app no reclasifica el CFO − CapEx anual.')
        fcf_base_used = fcf_base_m * 1e6 if fcf_base_m is not None else np.nan
        input_flows = st.checkbox('Introducir los cinco flujos directamente', key=f'dcf_manual_flows_{flow_type.value}')
        explicit_flows = None
        if input_flows:
            st.caption('Puedes reflejar pérdidas en los primeros años. El flujo terminal debe ser positivo y sostenible.')
            values = [st.number_input(f'{flow_type.value} año {yr} (M {company.currency})', value=None, step=100.0,
                                      key=f'dcf_cash_flow_{ticker_input}_{flow_type.value}_{yr}') for yr in range(1,6)]
            explicit_flows = [round(v*1e6,6) if v is not None else np.nan for v in values]

        hist_g_pct = (
            round(_clamp(company.historical_fcf_cagr * 100.0, -20.0, 35.0), 2)
            if company.historical_fcf_cagr is not None
            else 8.0
        )

        proj_mode = st.radio(
            "Modo de crecimiento anual",
            ["Escenarios (Base / Cons. / Opt.)", "Crecimiento Histórico Medio", "Manual por Año"],
            index=0, disabled=input_flows,
        )

        if proj_mode == "Crecimiento Histórico Medio":
            g_hist_override = st.slider(
                "Tasa anual constante (%)",
                min_value=-20.0,
                max_value=40.0,
                value=float(hist_g_pct),
                step=0.5,
            )
            growth_rates = [g_hist_override / 100.0] * 5
            if company.historical_fcf_cagr is not None:
                st.caption(f"Referencia histórica de CFO − CapEx: **{company.historical_fcf_cagr:.2%}**. No es crecimiento observado de FCFF o FCFE.")
        elif proj_mode == "Escenarios (Base / Cons. / Opt.)":
            scenario = st.selectbox("Escenario", ["Base", "Conservador", "Optimista"], index=0)
            delta_map = {"Conservador": -3.0, "Base": 0.0, "Optimista": 3.0}
            base_g_scen = _clamp(hist_g_pct + delta_map[scenario], -15.0, 35.0)
            g_start = st.slider(
                f"Crecimiento Año 1 — {scenario} (%)",
                min_value=-15.0,
                max_value=40.0,
                value=round(base_g_scen, 1),
                step=0.5,
            )
            fade_target = st.slider(
                "Convergencia Año 5 (%)",
                min_value=0.0,
                max_value=25.0,
                value=round(_clamp(g_start * 0.65, 0.0, 25.0), 1),
                step=0.5,
            )
            # Convergencia lineal desde Año 1 hasta Año 5
            growth_rates = [g / 100.0 for g in np.linspace(g_start, fade_target, 5)]
        else:
            growth_rates = []
            for yr in range(1, 6):
                g_y = st.slider(
                    f"Crecimiento Año {yr} (%)",
                    min_value=-25.0,
                    max_value=50.0,
                    value=float(round(_clamp(hist_g_pct * (0.9 ** (yr - 1)), -25.0, 50.0), 1)),
                    step=0.5,
                )
                growth_rates.append(g_y / 100.0)

        terminal_g_pct = st.slider(
            "Crecimiento perpetuo g (%)",
            min_value=-5.0,
            max_value=5.0,
            value=2.5,
            step=0.1,
            help="Debe ser menor que la tasa de descuento y coherente con la reinversión y la rentabilidad a largo plazo. La app no demuestra la sostenibilidad del supuesto.",
        )
        terminal_g = terminal_g_pct / 100.0

        # --- 4. Calibración de los 3 Modelos de Coste de Capital ---
        st.header("4. Modelos de Tasa de Descuento")

        with st.expander("CAPM (Prima de Mercado)", expanded=False):
            erp_hist = estimate_historical_erp(bundle)
            erp_mode = st.radio("Origen de ERP", ["Manual (recomendado)", "Histórica (ventana 5 años)"], index=0)
            if erp_mode == "Manual (recomendado)":
                erp_pct = st.slider("Prima de Riesgo de Mercado ERP (%)", 2.0, 10.0, 5.0, 0.1)
            else:
                if erp_hist is None:
                    st.caption('ERP histórica N/D: faltan retornos consecutivos con Rf. El control siguiente es un supuesto manual.')
                    erp_pct = st.slider('ERP manual de respaldo (%)', 2.0, 10.0, 5.0, .1)
                else:
                    erp_pct = erp_hist * 100.0
                    st.caption(f'ERP histórica: {erp_hist:.2%} anualizada, calculada con el tramo mensual disponible. No es una previsión.')
            erp_used = erp_pct / 100.0

        with st.expander("APT (Primas Macroeconómicas λ)", expanded=False):
            st.caption('Las primas λ son supuestos manuales anuales. Cambiar el escenario solo cambia el punto de partida de esos supuestos.')
            apt_scen = st.selectbox("Escenario macroeconómico", list(APT_SCENARIOS.keys()), index=0)
            sc_vals = APT_SCENARIOS[apt_scen]
            apt_include_mkt = st.checkbox("Incluir factor Mkt-RF junto a macro", value=False)
            lam_cpi = st.slider(
                "λ Cambio de la inflación mensual [% anual]",
                -8.0,
                8.0,
                float(sc_vals["CPI_Inflation_Change"]),
                0.25,
                key=f"apt_{apt_scen}_cpi",
            )
            lam_term = st.slider(
                "λ Curva Tipos (10Y-2Y) [% anual]",
                -8.0,
                8.0,
                float(sc_vals["Term_Spread_Chg"]),
                0.25,
                key=f"apt_{apt_scen}_term",
            )
            lam_ip = st.slider(
                "λ Producción Industrial [% anual]",
                -8.0,
                8.0,
                float(sc_vals["INDPRO_Growth"]),
                0.25,
                key=f"apt_{apt_scen}_ip",
            )
            lam_cred = st.slider(
                "λ Spread Crédito (BAA-10Y) [% anual]",
                -8.0,
                8.0,
                float(sc_vals["Credit_Spread_Chg"]),
                0.25,
                key=f"apt_{apt_scen}_cred",
            )
            apt_premia = {
                "CPI_Inflation_Change": lam_cpi / 100.0,
                "Term_Spread_Chg": lam_term / 100.0,
                "INDPRO_Growth": lam_ip / 100.0,
                "Credit_Spread_Chg": lam_cred / 100.0,
            }

        with st.expander("Fama-French 5 Factores (Primas)", expanded=False):
            ff_mode = st.radio(
                "Referencia de primas FF5",
                ["Histórico Largo (20 años)", "Últimos 5 años", "Manual"],
                index=0,
            )
            if ff_mode == "Histórico Largo (20 años)":
                ff_defaults = estimate_ff5_historical_premia(bundle.ff5_factors, window_years=None)
            elif ff_mode == "Últimos 5 años":
                ff_defaults = estimate_ff5_historical_premia(bundle.ff5_factors, window_years=5)
            else:
                ff_defaults = estimate_ff5_historical_premia(bundle.ff5_factors, window_years=None)

            st.caption('Primas editables: las cifras iniciales son medias históricas anualizadas si hay datos, o referencias didácticas sin datos. Al cambiarlas, son supuestos manuales.')
            ff_premia: Dict[str, float] = {}
            for col in FF5_COLS:
                def_pct = round(_clamp(ff_defaults[col] * 100.0, -10.0, 15.0), 2)
                val_pct = st.slider(
                    f"Prima {FF5_LABELS[col]} (%)",
                    min_value=-10.0,
                    max_value=15.0,
                    value=float(def_pct),
                    step=0.1,
                    key=f"ff5_{ff_mode}_{col}",
                )
                ff_premia[col] = val_pct / 100.0

        st.header(f'5. Valoración con {flow_type.rate_label} manual')
        manual_rate_pct = st.number_input(f'{flow_type.rate_label} manual (%)', min_value=0.1, max_value=50.0,
                                          value=None, step=0.1, key=f'dcf_manual_rate_{ticker_input}_{flow_type.value}',
                                          help='Supuesto del usuario en la moneda de los flujos. No es un resultado de las regresiones.')
        with st.expander('Ejemplo reproducible · Apple (AAPL)', expanded=False):
            st.markdown(
                '**Ejercicio didáctico, no valoración de Apple.** No necesitas cotización ni CSV. '
                'Introduce **AAPL** como ticker, selecciona **FCFF empresarial · WACC** y marca **Introducir los cinco flujos directamente**. '
                'Escribe `100000` en cada uno (millones USD). Deja la base vacía. '
                'Fija el **WACC manual en 9 %** y el **crecimiento perpetuo en 2,5 %**.'
            )
            st.caption(
                'En la tabla, el valor empresa (EV) es 1.413.856,93 millones USD (1,413.86B en pantalla). '
                'Patrimonio y valor por acción quedan en N/D si no se completa el puente. '
                'El valor por acción requiere además un conteo puntual de acciones o un supuesto provisional explícito.'
            )
        _render_support_sidebar()

    # ---------------------------------------------------------------------------
    # Ejecución de Modelos de Descuento y Motor DCF (recálculo instantáneo)
    # ---------------------------------------------------------------------------
    can_regress = usd_market_allowed and as_of == today and not bundle.stock_returns.empty
    kd_used, tax_used = wacc_inputs.kd, wacc_inputs.usable_tax_rate
    wacc_e, wacc_d = wacc_inputs.equity, wacc_inputs.debt
    if can_regress:
        reg_capm = run_capm(
            bundle, rf_used, erp_used, kd_used, tax_used, wacc_e, wacc_d
        )
        reg_apt = run_apt(
            bundle,
            rf_used,
            apt_premia,
            kd_used,
            tax_used,
            wacc_e,
            wacc_d,
            include_market=apt_include_mkt,
            erp_for_market=erp_used,
        )
        reg_ff5 = run_ff5(
            bundle, rf_used, ff_premia, kd_used, tax_used, wacc_e, wacc_d
        )
    else:
        if currency_block:
            missing = currency_block
        elif as_of < today:
            missing = "Corte histórico: no hay factores retrospectivos verificados; el modo manual sigue disponible."
        else:
            missing = "Aporta un CSV válido para ajustar el modelo. El WACC requiere entradas adicionales."
        reg_capm, reg_apt, reg_ff5 = [RegressionSummary(n, False, missing) for n in ("CAPM", "APT (Macro)", "Fama-French 5F")]
    dcf_results: List[DCFResult] = []
    options = [(r.model_name, r.ke, r.wacc, r.available, r.error_message) for r in (reg_capm, reg_apt, reg_ff5)]
    manual_label = f'{flow_type.rate_label} manual'
    if manual_rate_pct is not None:
        manual = manual_rate_pct/100.0
        options.append((manual_label, manual if flow_type is FlowType.FCFE else np.nan,
                        manual if flow_type is FlowType.FCFF else np.nan, True, None))
    for name, ke, wacc, available, error in options:
        if available and name != manual_label and flow_type is FlowType.FCFF and wacc_inputs.issue:
            available, error = False, wacc_inputs.issue
        if not available:
            dcf_results.append(DCFResult(model_name=name, valid=False, error_message=error,
                                         ke=np.nan, wacc=np.nan, terminal_growth=terminal_g, flow_type=flow_type,
                                         error_code=DCFError.MODEL_UNAVAILABLE))
            continue
        result = compute_dcf(model_name=name, fcf_base=fcf_base_used, growth_rates=growth_rates,
                             ke=ke, wacc=wacc, terminal_growth=terminal_g,
                             cash=company.cash_and_equivalents, total_debt=company.total_debt,
                             diluted_shares=company.diluted_shares, current_price=company.current_price,
                             flow_type=flow_type, explicit_flows=explicit_flows, bridge_context=bridge_ctx)
        dcf_results.append(result)

    render_finance_help('inputs','dcf_inputs')

    # Encabezado con perfil del activo
    st.subheader(f"{company.name} ({company.ticker}) — {company.industry}")
    if company.sec_source:
        st.link_button("Consultar presentaciones SEC del emisor", company.sec_source)

    st.caption("El valor depende de los flujos que introduzcas. La app comprueba las condiciones numéricas de Gordon; no demuestra la sostenibilidad de la reinversión terminal.")
    period=company.sec_period
    if period and period.selected:
        flow=period.selected
        with st.expander("Periodo contable y procedencia SEC", expanded=False):
            st.caption(f"Corte: {period.as_of} (fecha SEC, Nueva York). {flow.mode}: {flow.start} a {flow.end}. Moneda contable: {flow.currency}.")
            st.markdown(f"**CFO − CapEx SEC mapeado ({flow.mode}): {flow.descriptive_cfo_less_capex / 1e6:,.2f} M {flow.currency}.** No es un FCFF ni un FCFE automático.")
            if flow.capex_refs[0].tag in {'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities','PaymentsToAcquirePropertyPlantAndEquipment'}:
                st.caption('El CapEx de esta línea corresponde a compras de inmovilizado material (PP&E). No resta intangibles publicados por separado ni equivale a la inversión total.')
            else:
                st.caption('El alcance del CapEx corresponde a la etiqueta SEC que se muestra abajo. No presupone incluir toda la inversión.')
            if flow.mode=='TTM':
                st.caption("TTM descriptivo = ejercicio completo + acumulado fiscal actual − acumulado comparable del año anterior. No se anualiza un trimestre.")
            filings={r.filing for r in (*flow.cfo_refs,*flow.capex_refs,period.cash,period.debt) if r}
            for filing in sorted(filings,key=lambda f:f.filed,reverse=True):
                st.link_button(f"{filing.form} · presentado {filing.filed}",filing.url)
            src=[]
            for short, refs in (("CFO", flow.cfo_refs), ("CapEx mapeado",flow.capex_refs)):
                for i, r in enumerate(refs):
                    src.append({"Partida":short, "Base":("FY", "YTD actual", "YTD comparable")[i], "Valor":r.value,
                                "Unidad":r.unit,"Inicio":r.start,"Cierre":r.end,"Publicado":r.filing.filed,"Etiqueta":r.tag,"SEC":r.filing.url})
            for label,r,used in (("Caja SEC",period.cash,company.cash_and_equivalents),("Deuda SEC",period.debt,company.total_debt)):
                if r:
                    src.append({"Partida":label,"Base":"Saldo SEC" if np.isfinite(used) and np.isclose(used,r.value,rtol=1e-10,atol=.01) else "Saldo SEC sustituido o no usado",
                                "Valor":r.value,"Unidad":r.unit,"Inicio":"No aplica", "Cierre":r.end,"Publicado":r.filing.filed,"Etiqueta":r.tag,"SEC":r.filing.url})
            st.dataframe(pd.DataFrame(src),hide_index=True,width="stretch",column_config={"SEC":st.column_config.LinkColumn("Documento SEC",display_text="Abrir"),"Valor":st.column_config.NumberColumn("Valor",format="localized")})
            st.caption("Las referencias SEC no se traspasan solas al puente: caja excedentaria, deuda y arrendamientos requieren conciliar su alcance. El promedio diluido del BPA no es un conteo puntual.")
            if period.latest_annual:
                fy=period.latest_annual
                st.caption(f"FY descriptivo: {fy.start} a {fy.end}, CFO − CapEx mapeado {fy.descriptive_cfo_less_capex / 1e6:,.2f} M {fy.currency}.")
    st.caption(f'Base por acción: {share_label}.' + (f' Fecha {share_basis.on}.' if share_basis.count else ''))
    if share_basis.basis in {ShareQuality.BASICAS,ShareQuality.RSU_SCENARIO}:
        st.warning('El valor por acción y toda la sensibilidad son provisionales. El conteo no demuestra dilución total.')
    if flow_type is FlowType.FCFF:
        bridge_preview=bridge_ctx.apply(0.)
        if bridge_preview.missing:
            st.caption('Puente: no se publica patrimonio si hay partidas sin conciliar. Revisa los controles de la barra lateral.')
        if bridge_preview.status=='VALID':
            st.caption(f'Puente al {bridge_ctx.balance_date}: ajuste neto a EV {_fmt_big_number(bridge_preview.adjusted_from_ev, sym)}. Partidas introducidas por el usuario.')
        with st.expander('Conciliación de EV a patrimonio común',expanded=False):
            items={x.claim:x for x in bridge_ctx.items}
            rows=[]
            for claim,label in CLAIM_LABELS.items():
                row=items.get(claim)
                if claim is Claim.LEASES and claim.value not in bridge_preview.missing and not row:
                    treatment=('Incluido en deuda' if bridge_ctx.financing_lease_already_in_debt else 'No se resta por separado; revisar política del FCFF')
                    rows.append({'Partida':label,'Importe':'No separado','Estado':treatment,'Cierre':'','Disponible':''})
                elif row:
                    rows.append({'Partida':label,'Importe':_fmt_big_number(row.amount,sym) if row.amount is not None else 'No aplica',
                                 'Estado':'No aplica, según revisión manual' if row.state is NumberStatus.NA else 'Supuesto manual',
                                 'Cierre':str(row.as_at),'Disponible':str(row.available)})
                else:
                    rows.append({'Partida':label,'Importe':'N/D','Estado':'Pendiente de conciliar','Cierre':'','Disponible':''})
            st.dataframe(pd.DataFrame(rows),width='stretch',hide_index=True)

    if company.reference_price_date:
        st.caption(f"Precio manual de referencia: {company.reference_price_date}. No es una cotización automática.")
    all_warnings = company.warnings + bundle.warnings
    if all_warnings:
        with st.expander(f"Avisos de calidad de datos ({len(all_warnings)})", expanded=False):
            for w in all_warnings:
                st.warning(w)

    # Pestañas principales
    tab_dcf, tab_models, tab_sens = st.tabs(
        [
            "📊 Resumen y Valoración DCF",
            "🧮 Modelos de Tasa de Descuento (CAPM / APT / FF5)",
            "🔥 Sensibilidad y Datos Históricos",
        ]
    )

    # ---------------------------------------------------------------------------
    # TAB 1: Resumen y Valoración DCF
    # ---------------------------------------------------------------------------
    with tab_dcf:
        k1, k2 = st.columns(2)
        k1.metric("Precio aportado", f"{sym}{company.current_price:,.2f}" if company.current_price>0 else "No introducido")
        k2.metric("Capitalización de referencia", _fmt_big_number(company.market_cap, sym))
        shown = [r for r in dcf_results if can_regress or r.model_name==manual_label]
        if not shown:
            st.info(f"Introduce {flow_type.value} y un {flow_type.rate_label} manual en la barra lateral o añade el histórico y los datos necesarios para los modelos.")
        for col_kpi, res in zip(st.columns(len(shown)) if shown else [], shown):
            if res.valid:
                delta_txt = f"MoS: {res.margin_of_safety_pct:+.1f}% | Upside: {res.upside_pct:+.1f}%" if res.margin_of_safety_pct is not None and res.upside_pct is not None else None
                col_kpi.metric(f"VI · {res.model_name}", f"{sym}{res.intrinsic_value:,.2f}", delta=delta_txt)
            else:
                col_kpi.metric(f"VI · {res.model_name}", "N/D")
        if shown:
            st.caption(ESTIMATION_NOTICE)
        for res in shown:
            if not res.valid and res.error_message:
                st.warning(f"**{res.model_name}:** {res.error_message}")
            for w in res.warnings:
                st.warning(f"**{res.model_name}:** {w}")

        bar_labels, bar_values, bar_colors, bar_texts = [], [], [], []
        if company.current_price > 0:
            bar_labels, bar_values, bar_colors, bar_texts = ["Precio aportado"], [company.current_price], ["#1E293B"], [f"{sym}{company.current_price:,.2f}"]
        for res in shown:
            if res.valid:
                bar_labels.append(res.model_name)
                bar_values.append(res.intrinsic_value)
                bar_colors.append(MODEL_COLORS.get(res.model_name, "#2563EB"))
                mos_str = f" (MoS {res.margin_of_safety_pct:+.1f}%)" if res.margin_of_safety_pct is not None else ""
                bar_texts.append(f"{sym}{res.intrinsic_value:,.2f}{mos_str}")

        fig_cmp = go.Figure(
            go.Bar(
                x=bar_labels,
                y=bar_values,
                marker_color=bar_colors,
                text=bar_texts,
                textposition="outside",
            )
        )
        if company.current_price > 0:
            fig_cmp.add_hline(
                y=company.current_price,
                line_dash="dash",
                line_color="#DC2626",
                annotation_text=f"Precio aportado: {sym}{company.current_price:,.2f}",
                annotation_position="top right",
            )
        fig_cmp.update_layout(
            title="Valor intrínseco por acción y precio de referencia",
            yaxis_title=f"Precio ({company.currency})",
            height=400,
            margin=dict(t=55, b=40, l=40, r=20),
        )
        if bar_values:
            st.plotly_chart(fig_cmp, width="stretch")

        if shown:
            st.markdown("#### Tabla Comparativa de Valoración DCF")
            comp_df = build_comparison_table(shown)
            comp_df = comp_df.replace({"nan%": "N/D", "N/A (WACC <= g)": "N/D"})
            st.dataframe(comp_df, width="stretch", hide_index=True)
        st.caption(
            "Nota: **Margen de Seguridad** = $(VI - P) / VI$. **Upside** = $(VI - P) / P$. "
            'Es una diferencia calculada frente al precio de referencia, no una medida de protección frente a pérdidas. '
            f"Magnitudes monetarias en {company.currency}, en miles de millones (B) o millones (M)."
        )

        # Detalle de proyección a 5 años
        valid_dcfs = [r for r in dcf_results if not r.projections.empty and (r.valid or r.enterprise_value is not None or r.equity_value is not None)]
        if valid_dcfs:
            st.markdown("#### Proyección de Flujos de Caja Descontados (5 años)")
            sel_name = st.selectbox(
                f"Mostrar flujos descontados con {flow_type.rate_label} de:",
                [r.model_name for r in valid_dcfs],
                index=0,
            )
            sel_dcf = next(r for r in valid_dcfs if r.model_name == sel_name)
            if (sel_dcf.valid and company.reporting_currency and sel_dcf.intrinsic_value is not None
                    and np.isfinite(sel_dcf.intrinsic_value) and sel_dcf.intrinsic_value > 0):
                if st.button('Mostrar este escenario en el Resumen de la empresa', key='dcf_to_mesa'):
                    snapshot = dict(value=float(sel_dcf.intrinsic_value), currency=company.reporting_currency,
                                    date=as_of, method=f'{flow_type.value} · {sel_dcf.model_name}', source=company.sec_source)
                    st.session_state.setdefault('mn_fair_values', {})[ticker_input] = snapshot
                    st.success(f'Escenario fijado para {ticker_input} en esta sesión. Ábrelo en Mesa de análisis → Empresa → Resumen.')
            proj = sel_dcf.projections.copy()
            use_billions = abs(proj["FCF_Proyectado"]).max() >= 1e9
            divisor = 1e9 if use_billions else 1e6
            unit_label = "B" if use_billions else "M"
            unit_long = "Miles de millones" if use_billions else "Millones"

            c1, c2 = st.columns([1.3, 1.0])
            with c1:
                fig_proj = go.Figure()
                fig_proj.add_trace(
                    go.Bar(
                        x=proj["Año"],
                        y=proj["FCF_Proyectado"] / divisor,
                        name=f"{flow_type.value} proyectado (nominal)",
                        marker_color="#60A5FA",
                    )
                )
                fig_proj.add_trace(
                    go.Bar(
                        x=proj["Año"],
                        y=proj["PV_FCF"] / divisor,
                        name=f"PV({flow_type.value}) · {flow_type.rate_label} {sel_dcf.discount_rate:.2%}",
                        marker_color=MODEL_COLORS.get(sel_dcf.model_name, "#1D4ED8"),
                    )
                )
                fig_proj.update_layout(
                    barmode="group",
                    title=f"{flow_type.value} nominal y descontado · {sel_dcf.model_name}",
                    yaxis_title=f"{unit_long} ({company.currency})",
                    height=340,
                    margin=dict(t=45, b=85, l=40, r=20),
                    legend=dict(orientation="h", yanchor="top", y=-0.28, xanchor="left", x=0),
                )
                st.plotly_chart(fig_proj, width="stretch")

            with c2:
                proj_fmt = proj.copy()
                proj_fmt["FCF_Proyectado"] = proj_fmt["FCF_Proyectado"] / divisor
                proj_fmt["PV_FCF"] = proj_fmt["PV_FCF"] / divisor
                fcf_col_lbl = f"{flow_type.value} ({unit_label})"
                pv_col_lbl = f"PV({flow_type.value}) ({unit_label})"
                st.dataframe(
                    proj_fmt.rename(
                        columns={
                            "FCF_Proyectado": fcf_col_lbl,
                            "Factor_Descuento": "Factor Desc.",
                            "PV_FCF": pv_col_lbl,
                        }
                    ).style.format(
                        {
                            "Crecimiento": "{:+.2%}",
                            fcf_col_lbl: "{:,.2f}",
                            "Factor Desc.": "{:.4f}",
                            pv_col_lbl: "{:,.2f}",
                        }, na_rep="N/D"
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.info(
                    f"**Valor Terminal (Año 5):** {_fmt_big_number(sel_dcf.terminal_value, sym)}  \n"
                    f"**PV(Valor Terminal):** {_fmt_big_number(sel_dcf.pv_terminal_value, sym)} " +
                    (f"({sel_dcf.tv_pct_of_ev:.1f}% del {'EV' if flow_type is FlowType.FCFF else 'patrimonio'})" if sel_dcf.tv_pct_of_ev is not None else "")
                )

    # ---------------------------------------------------------------------------
    # TAB 2: Modelos de Tasa de Descuento
    # ---------------------------------------------------------------------------
    with tab_models:
        render_finance_help('models','dcf_models')
        st.info('Modelos exploratorios: se usan las series descargadas, no las versiones disponibles históricamente en cada fecha. No son predicciones ni una prueba retrospectiva de inversión.')
        st.caption('APT usa meses de observación anteriores (CPI y producción: dos meses; curva y diferencial: uno), sin certificar la fecha exacta de publicación. CAPM y FF5 son ajustes contemporáneos de retornos históricos; no tratan el factor realizado como conocido de antemano.')
        st.markdown('[Ediciones históricas macro (ALFRED)](https://alfred.stlouisfed.org/help) · [Revisiones de la biblioteca Kenneth French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library.html)')
        render_wacc_provenance(company, wacc_inputs, wacc_meta)
        avail_regs = [r for r in (reg_capm, reg_apt, reg_ff5) if r.available]
        if avail_regs:
            c_w1, c_w2 = st.columns([1.4, 1.0])
            with c_w1:
                names = [r.model_name for r in avail_regs]
                fig_wacc = go.Figure()
                fig_wacc.add_trace(
                    go.Bar(
                        name="Ke (Coste Capital Propio)",
                        x=names,
                        y=[r.ke * 100.0 for r in avail_regs],
                        marker_color="#2563EB",
                        text=[f"{r.ke:.2%}" for r in avail_regs],
                        textposition="outside",
                    )
                )
                fig_wacc.add_trace(
                    go.Bar(
                        name="WACC",
                        x=names,
                        y=[r.wacc * 100.0 for r in avail_regs],
                        marker_color="#059669",
                        text=[f"{r.wacc:.2%}" if np.isfinite(r.wacc) else "" for r in avail_regs],
                        textposition="outside",
                    )
                )
                fig_wacc.add_trace(
                    go.Bar(
                        name="Kd neto impuestos",
                        x=names,
                        y=[r.after_tax_kd * 100.0 for r in avail_regs],
                        marker_color="#F59E0B",
                        text=[f"{r.after_tax_kd:.2%}" if np.isfinite(r.after_tax_kd) else "" for r in avail_regs],
                        textposition="outside",
                    )
                )
                fig_wacc.update_layout(
                    barmode="group",
                    title="Comparativa de Tasas: Ke, WACC y Kd(1-T)",
                    yaxis_title="Tasa anual (%)",
                    height=340,
                    margin=dict(t=78, b=30, l=40, r=20),
                    legend=dict(orientation="h", yanchor="top", y=1.13, xanchor="right", x=1),
                )
                st.plotly_chart(fig_wacc, width="stretch")

            with c_w2:
                if np.isfinite(wacc_e) and np.isfinite(wacc_d):
                    w_e = avail_regs[0].weight_e
                    w_d = avail_regs[0].weight_d
                    fig_pie = go.Figure(
                        go.Pie(
                            labels=["Capital Propio (E)", "Deuda de la estimación (D)"],
                            values=[wacc_e, wacc_d],
                            hole=0.55,
                            marker_colors=["#2563EB", "#F59E0B"],
                        )
                    )
                    fig_pie.update_layout(
                        title=f"Estructura de Capital (E/V = {w_e:.1%} | D/V = {w_d:.1%})",
                        height=340,
                        margin=dict(t=45, b=20, l=20, r=20),
                    )
                    st.plotly_chart(fig_pie, width="stretch")
                else:
                    st.caption("Pesos E/D: N/D hasta completar los datos del WACC.")

        sub_capm, sub_apt, sub_ff5 = st.tabs(["CAPM", "APT (Macroeconómico)", "Fama-French 5 Factores"])
        with sub_capm:
            _render_regression_detail(reg_capm, rf_used, company.ticker)
        with sub_apt:
            _render_regression_detail(reg_apt, rf_used, company.ticker)
            st.caption(
                "Nota: **Beta** corresponde a la sensibilidad sobre factores macro estandarizados por la volatilidad "
                "del mercado (misma escala que la Beta CAPM, preservando R², t-stats y p-values). "
                "**Beta_Raw** muestra la pendiente econométrica directa sobre el cambio decimal del factor."
            )
        with sub_ff5:
            _render_regression_detail(reg_ff5, rf_used, company.ticker)

    # ---------------------------------------------------------------------------
    # TAB 3: Sensibilidad y Datos Históricos
    # ---------------------------------------------------------------------------
    with tab_sens:
        render_finance_help('outputs','dcf_outputs')
        valid_dcfs_s = [r for r in dcf_results if r.valid]
        if valid_dcfs_s:
            st.markdown(f"#### Matriz de sensibilidad: {flow_type.rate_label} frente a g")
            sc1, sc2, sc3 = st.columns(3)
            with sc1:
                sens_model_name = st.selectbox(
                    "Modelo base para centrar el mapa de calor",
                    [r.model_name for r in valid_dcfs_s],
                    index=0,
                )
            with sc2:
                wacc_step_pct = st.select_slider(f"Paso de {flow_type.rate_label} (%)", options=[0.25, 0.50, 0.75, 1.0], value=0.50)
            with sc3:
                g_step_pct = st.select_slider("Paso de g (%)", options=[0.25, 0.50, 0.75], value=0.50)

            sens_target = next(r for r in valid_dcfs_s if r.model_name == sens_model_name)
            sens_df = build_sensitivity_matrix(
                fcf_base=fcf_base_used,
                growth_rates=growth_rates,
                base_wacc=sens_target.discount_rate,
                base_g=terminal_g,
                cash=company.cash_and_equivalents,
                total_debt=company.total_debt,
                diluted_shares=company.diluted_shares,
                current_price=company.current_price,
                wacc_step=wacc_step_pct / 100.0,
                g_step=g_step_pct / 100.0,
                n_steps=3, flow_type=flow_type, explicit_flows=explicit_flows, bridge_context=bridge_ctx,
            )

            text_matrix = [
                [f"{sym}{v:,.2f}" if np.isfinite(v) else "" for v in row]
                for row in sens_df.values
            ]
            fig_heat = go.Figure(
                data=go.Heatmap(
                    z=sens_df.values,
                    x=list(sens_df.columns),
                    y=list(sens_df.index),
                    colorscale="RdYlGn" if company.current_price > 0 else "Blues",
                    zmid=company.current_price if company.current_price > 0 else None,
                    text=text_matrix,
                    texttemplate="%{text}",
                    hoverongaps=False,
                    colorbar=dict(title=f"Valor ({company.currency})"),
                    hovertemplate=flow_type.rate_label + ": %{y}<br>g: %{x}<br>Valor Intrínseco: %{text}<extra></extra>",
                )
            )
            # Plotly does not draw text for NaN heatmap cells. Label them separately without assigning a numerical value.
            for i, rate_label in enumerate(sens_df.index):
                for j, growth_label in enumerate(sens_df.columns):
                    if not np.isfinite(sens_df.iat[i, j]):
                        fig_heat.add_annotation(x=growth_label, y=rate_label, text="N/D", showarrow=False,
                                                font=dict(color="#64748B", size=10))
            fig_heat.update_layout(
                title=(f"Valor por acción frente al precio aportado de {sym}{company.current_price:,.2f}"
                       if company.current_price > 0 else "Valor por acción sin precio de referencia"),
                xaxis_type="category",
                yaxis_type="category",
                xaxis_title="Tasa de crecimiento perpetuo (g)",
                yaxis_title=flow_type.rate_label,
                height=430,
                margin=dict(t=50, b=45, l=65, r=20),
            )
            st.plotly_chart(fig_heat, width="stretch")
        else:
            st.warning(f"No hay un escenario {flow_type.value} válido: consulta el motivo en Resumen y Valoración DCF.")

        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("#### Histórico contable: CFO − CapEx mapeado (no FCFF ni FCFE)")
            if not company.historical_fcf.empty:
                hf = company.historical_fcf.copy()
                max_abs = float(hf["FCF"].abs().max())
                hf_div = 1e9 if max_abs >= 1e9 else 1e6
                hf_unit = "Miles de millones" if max_abs >= 1e9 else "Millones"
                fig_fcf = go.Figure()
                if hf["OCF"].notna().any():
                    fig_fcf.add_trace(
                        go.Bar(x=hf["Year"], y=hf["OCF"] / hf_div, name="Flujo Operativo (OCF)", marker_color="#3B82F6")
                    )
                if hf["CapEx"].notna().any():
                    fig_fcf.add_trace(
                        go.Bar(x=hf["Year"], y=hf["CapEx"] / hf_div, name="CapEx (salida)", marker_color="#F59E0B")
                    )
                fig_fcf.add_trace(
                    go.Scatter(
                        x=hf["Year"],
                        y=hf["FCF"] / hf_div,
                        mode="lines+markers",
                        name="CFO − CapEx mapeado",
                        line=dict(color="#059669", width=3),
                        marker=dict(size=8),
                    )
                )
                fig_fcf.update_layout(
                    barmode="group",
                    yaxis_title=f"{hf_unit} ({company.currency})",
                    height=360,
                    margin=dict(t=30, b=35, l=40, r=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_fcf, width="stretch")
            else:
                st.info("No hay histórico de FCF disponible.")

        with ch2:
            st.markdown(f"#### Desempeño del CSV (base 100): {company.ticker} vs S&P 500 Total Return")
            if not bundle.stock_prices_norm.empty:
                pn = bundle.stock_prices_norm
                fig_px = go.Figure()
                fig_px.add_trace(
                    go.Scatter(x=pn.index, y=pn[company.ticker], name=company.ticker, line=dict(color="#2563EB", width=2.5))
                )
                fig_px.add_trace(
                    go.Scatter(x=pn.index, y=pn["S&P 500 retorno total"], name="S&P 500 retorno total", line=dict(color="#64748B", width=2, dash="dash"))
                )
                fig_px.update_layout(
                    yaxis_title="Índice Base 100",
                    height=360,
                    margin=dict(t=30, b=35, l=40, r=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_px, width="stretch")
            else:
                st.info("Añade tu CSV si quieres ver tu histórico normalizado.")

        # Instantánea de inputs y estado de APIs
        st.markdown("#### Resumen de Inputs Extraídos y Estado de Fuentes")
        with st.expander('Versión ejecutada del DCF',expanded=False):
            st.caption(f'Compilación DCF: {build_fingerprint()} · Python {platform.python_version()} · Streamlit {st.__version__}.')
            st.caption('El identificador cubre el código del DCF y su archivo de dependencias; se puede cotejar con el registro de pruebas del repositorio.')
        ic1, ic2 = st.columns(2)
        with ic1:
            snap_df = pd.DataFrame(
                [
                    (f"Acciones para valoración ({share_label})", f"{company.diluted_shares / 1e6:,.2f}M" if np.isfinite(company.diluted_shares) else "N/D"),
                    ("Deuda total financiera (D)", _fmt_big_number(company.total_debt, sym)),
                    ("Caja y activos líquidos SEC, no caja excedentaria", _fmt_big_number(company.cash_and_equivalents, sym)),
                    ("Intereses contables (último FY compatible)", _fmt_big_number(company.wacc_accounting.interest.value, sym) if company.wacc_accounting.interest else "N/D"),
                    ("Kd aportado para WACC", f"{kd_used:.2%}" if np.isfinite(kd_used) else "N/D: no aplicado"),
                    ("Ajuste fiscal efectivo del WACC", f"{tax_used:.2%}" if np.isfinite(kd_used) else "N/D: no aplicado"),
                    ("Rf de los modelos automáticos", f"{rf_used:.2%}" if can_regress else "N/D: no aplicada"),
                    ("Mes observado Rf (si hay GS10)",str(company.rf_observation_date or "N/D")),
                    ("Fecha del precio manual",str(company.reference_price_date or "N/D")),
                    ("Fecha del conteo básico SEC",str(company.market_shares_date or "N/D")),
                    ("Publicación del conteo SEC",str(company.market_shares_filed or "N/D")),
                ],
                columns=["Métrica", "Valor"],
            )
            st.dataframe(snap_df, width="stretch", hide_index=True)

        with ic2:
            status_df = pd.DataFrame(list(bundle.status.items()), columns=["Fuente de Datos", "Estado"])
            st.dataframe(status_df, width="stretch", hide_index=True)
