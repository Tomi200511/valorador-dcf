"""
app.py
------
Aplicación interactiva en Streamlit para valoración DCF comparativa
(CAPM vs APT macroeconómico vs Fama-French 5 Factores).

Ejecución:
    streamlit run app.py
"""

from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_loader import (
    CompanyFundamentals,
    MarketBundle,
    fetch_company_fundamentals,
    fetch_market_data,
)
from mesa_view import render_mesa

from dcf_engine import (
    DCFResult,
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
        "CPI_Surprise": -2.0,
        "Term_Spread_Chg": 1.0,
        "INDPRO_Growth": 2.5,
        "Credit_Spread_Chg": -2.5,
    },
    "Expansión Económica": {
        "CPI_Surprise": -1.0,
        "Term_Spread_Chg": 1.5,
        "INDPRO_Growth": 4.0,
        "Credit_Spread_Chg": -1.5,
    },
    "Estanflación / Tensión": {
        "CPI_Surprise": -4.0,
        "Term_Spread_Chg": -1.0,
        "INDPRO_Growth": 1.0,
        "Credit_Spread_Chg": -4.5,
    },
    "Aterrizaje Suave": {
        "CPI_Surprise": -1.5,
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
def load_all_data(ticker: str) -> tuple[CompanyFundamentals, MarketBundle]:
    """Caché de 1 hora para que los deslizadores recalculen al instante sin re-descargar APIs."""
    company = fetch_company_fundamentals(ticker)
    bundle = fetch_market_data(ticker, years=5, ff_history_years=20)
    return company, bundle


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

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Ke Anual", f"{reg.ke:.2%}")
    m2.metric("WACC", f"{reg.wacc:.2%}")
    m3.metric("R² / R² Ajust.", f"{reg.r_squared:.3f} / {reg.adj_r_squared:.3f}")
    m4.metric("Alpha Anualizada", f"{reg.alpha_annual:+.2%}", f"p={reg.alpha_pvalue:.3f}")
    m5.metric("Observaciones (F)", f"{reg.n_obs} m", f"F={reg.f_stat:.2f} (p={reg.f_pvalue:.3f})")

    st.markdown("#### Exposición a Factores (OLS) y Contribución a Ke")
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
        use_container_width=True,
        hide_index=True,
    )

    c_left, c_right = st.columns(2)
    with c_left:
        st.plotly_chart(_build_ke_waterfall(reg, rf_rate), use_container_width=True)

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
                title=f"Línea Característica (SCL): {ticker} vs S&P 500",
                xaxis_title="Exceso de retorno S&P 500 (Rm - Rf, % mensual)",
                yaxis_title=f"Exceso de retorno {ticker} (Ri - Rf, % mensual)",
                height=370,
                margin=dict(t=45, b=40, l=40, r=20),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig_sc, use_container_width=True)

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
            st.plotly_chart(fig_corr, use_container_width=True)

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
            st.plotly_chart(fig_b, use_container_width=True)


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


st.title("Valorador DCF y Mesa de análisis")
st.caption("Estimación modular de Ke y WACC mediante **CAPM**, **APT Macroeconómico (FRED)** y **Fama-French 5 Factores**.")

dcf_page, mesa_page = st.tabs(
    ["Valorador DCF", "Mesa de análisis"], key="seccion_principal", on_change="rerun"
)

with st.container():
    st.divider()
    st.markdown("**Aviso legal**")
    st.caption(
        "Esta herramienta tiene fines exclusivamente educativos e informativos. "
        "No constituye asesoramiento financiero ni una recomendación de compra o venta."
    )
    st.caption(
        "El valorador usa datos de fuentes públicas: Yahoo Finance, FRED y la biblioteca de Kenneth French. "
        "Pueden llegar con retraso o estar sujetos a límites temporales de consulta, especialmente en horas punta. "
        "Si ocurre, inténtalo de nuevo más tarde o pulsa «Actualizar Datos en Vivo»."
    )

if mesa_page.open:
    with mesa_page:
        render_mesa()
    with st.sidebar:
        st.caption("Consulta cuentas, escenarios y comparables en la Mesa. Los parámetros del DCF están en su propia pestaña.")
        _render_support_sidebar()
    st.stop()

with dcf_page:
    with st.sidebar:
        st.header("1. Selección de Activo")
        ticker_input = st.text_input("Ticker bursátil", value="AAPL").strip().upper()
        if st.button("Actualizar Datos en Vivo", use_container_width=True):
            load_all_data.clear()

    if not ticker_input:
        st.info("Introduce un ticker válido en la barra lateral para comenzar.")
        with st.sidebar:
            _render_support_sidebar()
        st.stop()

    try:
        with st.spinner(f"Extrayendo estados financieros, FRED y Fama-French para {ticker_input}..."):
            company, bundle = load_all_data(ticker_input)
    except Exception as exc:
        st.error(f"Error al cargar los datos para **{ticker_input}**: {exc}")
        with st.sidebar:
            _render_support_sidebar()
        st.stop()

    sym = _currency_symbol(company.currency)

    with st.sidebar:
        # --- 2. Sobrescritura de parámetros financieros ---
        with st.expander("2. Parámetros Financieros (Rf, Kd, T, FCF)", expanded=False):
            rf_pct = st.number_input(
                f"Tasa libre de riesgo Rf (%) [{company.rf_source}]",
                min_value=0.0,
                max_value=15.0,
                value=round(_clamp(company.rf_rate * 100.0, 0.0, 15.0), 2),
                step=0.05,
            )
            kd_pct = st.number_input(
                "Coste de la deuda Kd (%) (override TIR bonos)",
                min_value=0.0,
                max_value=25.0,
                value=round(_clamp(company.cost_of_debt_est * 100.0, 0.0, 25.0), 2),
                step=0.10,
            )
            tax_pct = st.number_input(
                "Tasa impositiva efectiva T (%)",
                min_value=0.0,
                max_value=50.0,
                value=round(_clamp(company.effective_tax_rate * 100.0, 0.0, 50.0), 2),
                step=0.50,
            )
            fcf_base_m = st.number_input(
                f"FCF Base Año 0 (en millones de {company.currency})",
                value=round(company.fcf_base / 1e6, 2),
                step=100.0,
                help="Ajusta este valor manualmente si el último año tuvo partidas extraordinarias o FCF negativo.",
            )

        rf_used = rf_pct / 100.0
        kd_used = kd_pct / 100.0
        tax_used = tax_pct / 100.0
        fcf_base_used = fcf_base_m * 1e6

        # --- 3. Proyección de FCF y Valor Terminal ---
        st.header("3. Proyección FCF (5 años)")
        hist_g_pct = (
            round(_clamp(company.historical_fcf_cagr * 100.0, -20.0, 35.0), 2)
            if company.historical_fcf_cagr is not None
            else 8.0
        )

        proj_mode = st.radio(
            "Modo de crecimiento anual",
            ["Escenarios (Base / Cons. / Opt.)", "Crecimiento Histórico Medio", "Manual por Año"],
            index=0,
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
                st.caption(f"CAGR histórica detectada: **{company.historical_fcf_cagr:.2%}**")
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
            min_value=0.0,
            max_value=5.0,
            value=2.5,
            step=0.1,
            help="Debe ser inferior al WACC y típicamente alineado con inflación/PIB nominal de largo plazo (2.0% - 3.0%).",
        )
        terminal_g = terminal_g_pct / 100.0

        # --- 4. Calibración de los 3 Modelos de Coste de Capital ---
        st.header("4. Modelos de Tasa de Descuento")

        with st.expander("CAPM (Prima de Mercado)", expanded=False):
            erp_hist = estimate_historical_erp(bundle, rf_used)
            erp_mode = st.radio("Origen de ERP", ["Manual (recomendado)", "Histórica (ventana 5 años)"], index=0)
            if erp_mode == "Manual (recomendado)":
                erp_pct = st.slider("Prima de Riesgo de Mercado ERP (%)", 2.0, 10.0, 5.0, 0.1)
            else:
                erp_pct = round(_clamp(erp_hist * 100.0, -5.0, 20.0), 2)
                st.caption(f"ERP anualizada histórica (5a): **{erp_hist:.2%}**")
            erp_used = erp_pct / 100.0

        with st.expander("APT (Primas Macroeconómicas λ)", expanded=False):
            apt_scen = st.selectbox("Escenario macroeconómico", list(APT_SCENARIOS.keys()), index=0)
            sc_vals = APT_SCENARIOS[apt_scen]
            apt_include_mkt = st.checkbox("Incluir factor Mkt-RF junto a macro", value=False)
            lam_cpi = st.slider(
                "λ Inflación (Δ CPI) [% anual]",
                -8.0,
                8.0,
                float(sc_vals["CPI_Surprise"]),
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
                "CPI_Surprise": lam_cpi / 100.0,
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

        _render_support_sidebar()

    # ---------------------------------------------------------------------------
    # Ejecución de Modelos de Descuento y Motor DCF (recálculo instantáneo)
    # ---------------------------------------------------------------------------
    reg_capm = run_capm(
        bundle, rf_used, erp_used, kd_used, tax_used, company.market_cap, company.total_debt
    )
    reg_apt = run_apt(
        bundle,
        rf_used,
        apt_premia,
        kd_used,
        tax_used,
        company.market_cap,
        company.total_debt,
        include_market=apt_include_mkt,
        erp_for_market=erp_used,
    )
    reg_ff5 = run_ff5(
        bundle, rf_used, ff_premia, kd_used, tax_used, company.market_cap, company.total_debt
    )

    dcf_results: List[DCFResult] = []
    for reg in (reg_capm, reg_apt, reg_ff5):
        if reg.available:
            dcf_results.append(
                compute_dcf(
                    model_name=reg.model_name,
                    fcf_base=fcf_base_used,
                    growth_rates=growth_rates,
                    ke=reg.ke,
                    wacc=reg.wacc,
                    terminal_growth=terminal_g,
                    cash=company.cash_and_equivalents,
                    total_debt=company.total_debt,
                    diluted_shares=company.diluted_shares,
                    current_price=company.current_price,
                )
            )
        else:
            dcf_results.append(
                DCFResult(
                    model_name=reg.model_name,
                    valid=False,
                    error_message=reg.error_message,
                    ke=np.nan,
                    wacc=np.nan,
                    terminal_growth=terminal_g,
                )
            )

    # Encabezado con perfil del activo
    st.subheader(f"{company.name} ({company.ticker}) — {company.sector} | {company.industry}")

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
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("Precio de Mercado", f"{sym}{company.current_price:,.2f}")
        k2.metric("Capitalización (E)", _fmt_big_number(company.market_cap, sym))

        for col_kpi, res in zip((k3, k4, k5), dcf_results):
            if res.valid:
                delta_txt = (
                    f"MoS: {res.margin_of_safety_pct:+.1f}% | Upside: {res.upside_pct:+.1f}%"
                    if res.margin_of_safety_pct is not None
                    else f"Upside: {res.upside_pct:+.1f}%"
                )
                col_kpi.metric(f"VI — {res.model_name}", f"{sym}{res.intrinsic_value:,.2f}", delta=delta_txt)
            else:
                col_kpi.metric(f"VI — {res.model_name}", "N/A", delta="Revisar WACC > g", delta_color="off")

        for res in dcf_results:
            if not res.valid and res.error_message:
                st.error(f"**{res.model_name}:** {res.error_message}")
            for w in res.warnings:
                st.warning(f"**{res.model_name}:** {w}")

        # Gráfico comparativo Precio de Mercado vs 3 Valoraciones Intrínsecas
        bar_labels = ["Precio Actual"]
        bar_values = [company.current_price]
        bar_colors = ["#1E293B"]
        bar_texts = [f"{sym}{company.current_price:,.2f}"]

        for res in dcf_results:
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
        fig_cmp.add_hline(
            y=company.current_price,
            line_dash="dash",
            line_color="#DC2626",
            annotation_text=f"Mercado: {sym}{company.current_price:,.2f}",
            annotation_position="top right",
        )
        fig_cmp.update_layout(
            title="Comparativa: Precio de Mercado vs. Valor Intrínseco por Acción",
            yaxis_title=f"Precio ({company.currency})",
            height=400,
            margin=dict(t=55, b=40, l=40, r=20),
        )
        st.plotly_chart(fig_cmp, use_container_width=True)

        st.markdown("#### Tabla Comparativa de Valoración DCF")
        comp_df = build_comparison_table(dcf_results)
        st.dataframe(comp_df, use_container_width=True, hide_index=True)
        st.caption(
            "Nota: **Margen de Seguridad** = $(VI - P) / VI$. **Upside** = $(VI - P) / P$. "
            "Magnitudes monetarias en miles de millones (B) o millones (M)."
        )

        # Detalle de proyección a 5 años
        valid_dcfs = [r for r in dcf_results if r.valid]
        if valid_dcfs:
            st.markdown("#### Proyección de Flujos de Caja Descontados (5 años)")
            sel_name = st.selectbox(
                "Mostrar flujos descontados con el WACC de:",
                [r.model_name for r in valid_dcfs],
                index=0,
            )
            sel_dcf = next(r for r in valid_dcfs if r.model_name == sel_name)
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
                        name="FCF Proyectado (Nominal)",
                        marker_color="#60A5FA",
                    )
                )
                fig_proj.add_trace(
                    go.Bar(
                        x=proj["Año"],
                        y=proj["PV_FCF"] / divisor,
                        name=f"Valor Presente FCF (WACC {sel_dcf.wacc:.2%})",
                        marker_color=MODEL_COLORS.get(sel_dcf.model_name, "#1D4ED8"),
                    )
                )
                fig_proj.update_layout(
                    barmode="group",
                    title=f"FCF Nominal vs. Descontado — {sel_dcf.model_name}",
                    yaxis_title=f"{unit_long} ({company.currency})",
                    height=340,
                    margin=dict(t=45, b=30, l=40, r=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_proj, use_container_width=True)

            with c2:
                proj_fmt = proj.copy()
                proj_fmt["FCF_Proyectado"] = proj_fmt["FCF_Proyectado"] / divisor
                proj_fmt["PV_FCF"] = proj_fmt["PV_FCF"] / divisor
                fcf_col_lbl = f"FCF ({unit_label})"
                pv_col_lbl = f"PV(FCF) ({unit_label})"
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
                        }
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                st.info(
                    f"**Valor Terminal (Año 5):** {_fmt_big_number(sel_dcf.terminal_value, sym)}  \n"
                    f"**PV(Valor Terminal):** {_fmt_big_number(sel_dcf.pv_terminal_value, sym)} "
                    f"({sel_dcf.tv_pct_of_ev:.1f}% del EV)"
                )

    # ---------------------------------------------------------------------------
    # TAB 2: Modelos de Tasa de Descuento
    # ---------------------------------------------------------------------------
    with tab_models:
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
                        text=[f"{r.wacc:.2%}" for r in avail_regs],
                        textposition="outside",
                    )
                )
                fig_wacc.add_trace(
                    go.Bar(
                        name="Kd neto impuestos",
                        x=names,
                        y=[r.after_tax_kd * 100.0 for r in avail_regs],
                        marker_color="#F59E0B",
                        text=[f"{r.after_tax_kd:.2%}" for r in avail_regs],
                        textposition="outside",
                    )
                )
                fig_wacc.update_layout(
                    barmode="group",
                    title="Comparativa de Tasas: Ke, WACC y Kd(1-T)",
                    yaxis_title="Tasa anual (%)",
                    height=340,
                    margin=dict(t=45, b=30, l=40, r=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_wacc, use_container_width=True)

            with c_w2:
                w_e = avail_regs[0].weight_e
                w_d = avail_regs[0].weight_d
                fig_pie = go.Figure(
                    go.Pie(
                        labels=["Capital Propio (E)", "Deuda Total (D)"],
                        values=[company.market_cap, company.total_debt],
                        hole=0.55,
                        marker_colors=["#2563EB", "#F59E0B"],
                    )
                )
                fig_pie.update_layout(
                    title=f"Estructura de Capital (E/V = {w_e:.1%} | D/V = {w_d:.1%})",
                    height=340,
                    margin=dict(t=45, b=20, l=20, r=20),
                )
                st.plotly_chart(fig_pie, use_container_width=True)

        sub_capm, sub_apt, sub_ff5 = st.tabs(["CAPM", "APT (Macroeconómico)", "Fama-French 5 Factores"])
        with sub_capm:
            _render_regression_detail(reg_capm, rf_used, company.ticker)
            if company.raw_beta_yf is not None:
                st.caption(f"Referencia Beta 5Y reportada directamente por Yahoo Finance: **{company.raw_beta_yf:.2f}**.")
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
        valid_dcfs_s = [r for r in dcf_results if r.valid]
        if valid_dcfs_s:
            st.markdown("#### Matriz de Sensibilidad 2D: Valor Intrínseco (WACC vs. g)")
            sc1, sc2, sc3 = st.columns(3)
            with sc1:
                sens_model_name = st.selectbox(
                    "Modelo base para centrar el mapa de calor",
                    [r.model_name for r in valid_dcfs_s],
                    index=0,
                )
            with sc2:
                wacc_step_pct = st.select_slider("Paso de WACC (%)", options=[0.25, 0.50, 0.75, 1.0], value=0.50)
            with sc3:
                g_step_pct = st.select_slider("Paso de g (%)", options=[0.25, 0.50, 0.75], value=0.50)

            sens_target = next(r for r in valid_dcfs_s if r.model_name == sens_model_name)
            sens_df = build_sensitivity_matrix(
                fcf_base=fcf_base_used,
                growth_rates=growth_rates,
                base_wacc=sens_target.wacc,
                base_g=terminal_g,
                cash=company.cash_and_equivalents,
                total_debt=company.total_debt,
                diluted_shares=company.diluted_shares,
                current_price=company.current_price,
                wacc_step=wacc_step_pct / 100.0,
                g_step=g_step_pct / 100.0,
                n_steps=3,
            )

            text_matrix = [
                [f"{sym}{v:,.2f}" if np.isfinite(v) else "N/A" for v in row]
                for row in sens_df.values
            ]
            fig_heat = go.Figure(
                data=go.Heatmap(
                    z=sens_df.values,
                    x=list(sens_df.columns),
                    y=list(sens_df.index),
                    colorscale="RdYlGn",
                    zmid=company.current_price,
                    text=text_matrix,
                    texttemplate="%{text}",
                    colorbar=dict(title=f"Valor ({company.currency})"),
                    hovertemplate="WACC: %{y}<br>g: %{x}<br>Valor Intrínseco: %{text}<extra></extra>",
                )
            )
            fig_heat.update_layout(
                title=f"Mapa de Calor (Verde = Infravalorada vs. {sym}{company.current_price:,.2f} | Rojo = Sobrevalorada)",
                xaxis_title="Tasa de crecimiento perpetuo (g)",
                yaxis_title="WACC",
                height=430,
                margin=dict(t=50, b=45, l=65, r=20),
            )
            st.plotly_chart(fig_heat, use_container_width=True)
        else:
            st.warning("Ningún modelo DCF es válido actualmente (verifica que WACC > g).")

        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("#### Histórico de Free Cash Flow (OCF - CapEx)")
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
                        name="Free Cash Flow",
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
                st.plotly_chart(fig_fcf, use_container_width=True)
            else:
                st.info("No hay histórico de FCF disponible.")

        with ch2:
            st.markdown(f"#### Desempeño 5 años (Base 100): {company.ticker} vs S&P 500")
            if not bundle.stock_prices_norm.empty:
                pn = bundle.stock_prices_norm
                fig_px = go.Figure()
                fig_px.add_trace(
                    go.Scatter(x=pn.index, y=pn[company.ticker], name=company.ticker, line=dict(color="#2563EB", width=2.5))
                )
                fig_px.add_trace(
                    go.Scatter(x=pn.index, y=pn["S&P 500"], name="S&P 500", line=dict(color="#64748B", width=2, dash="dash"))
                )
                fig_px.update_layout(
                    yaxis_title="Índice Base 100",
                    height=360,
                    margin=dict(t=30, b=35, l=40, r=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(fig_px, use_container_width=True)
            else:
                st.info("No hay precios históricos normalizados disponibles.")

        # Instantánea de inputs y estado de APIs
        st.markdown("#### Resumen de Inputs Extraídos y Estado de Fuentes")
        ic1, ic2 = st.columns(2)
        with ic1:
            snap_df = pd.DataFrame(
                [
                    ("Acciones diluidas", f"{company.diluted_shares / 1e6:,.2f}M"),
                    ("Deuda total financiera (D)", _fmt_big_number(company.total_debt, sym)),
                    ("Caja y equivalentes", _fmt_big_number(company.cash_and_equivalents, sym)),
                    ("Deuda Neta (D - Cash)", _fmt_big_number(company.total_debt - company.cash_and_equivalents, sym)),
                    ("Gastos financieros (último año)", _fmt_big_number(company.interest_expense, sym)),
                    ("Kd aplicado", f"{kd_used:.2%}"),
                    ("Tasa impositiva T aplicada", f"{tax_used:.2%}"),
                    ("Rf aplicada", f"{rf_used:.2%}"),
                ],
                columns=["Métrica", "Valor"],
            )
            st.dataframe(snap_df, use_container_width=True, hide_index=True)

        with ic2:
            status_df = pd.DataFrame(list(bundle.status.items()), columns=["Fuente de Datos", "Estado"])
            st.dataframe(status_df, use_container_width=True, hide_index=True)
