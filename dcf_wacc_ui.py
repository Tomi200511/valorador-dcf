"""Streamlit inputs and provenance for the standalone DCF."""
from datetime import date

import streamlit as st

from dcf_wacc import resolve_wacc_inputs


def render_wacc_inputs(company, quote, as_of: date, enabled: bool):
    if not enabled:
        return resolve_wacc_inputs(reporting_currency=company.reporting_currency, cut=as_of,
                                   equity=None, equity_date=None, debt=None, debt_date=None, kd=None, kd_kind=''), None
    key = f'wacc_{company.ticker}_{as_of}'
    sec_debt = company.sec_period.debt if company.sec_period else None
    with st.expander('WACC · deuda, Kd y escudo fiscal', expanded=False):
        st.caption('Solo para el WACC estimado. No cambia el puente de valor empresa a patrimonio ni la tasa manual.')
        debt_kind = st.selectbox('Base de deuda para la ponderación (D)',
            ['Pendiente','Valor de mercado aportado','Deuda contable SEC como aproximación'], key=key+'_dk')
        debt = debt_at = None
        if debt_kind == 'Valor de mercado aportado':
            d_m = st.number_input('Valor de mercado de deuda financiera (M USD)', value=None, min_value=0., key=key+'_d')
            debt = d_m * 1e6 if d_m is not None else None
            debt_at = st.date_input('Fecha del valor de mercado de la deuda', value=None, max_value=as_of, key=key+'_dd')
            st.caption('Incluye toda la deuda financiera en la misma moneda que E; no restes la caja.')
        elif debt_kind == 'Deuda contable SEC como aproximación':
            if sec_debt and sec_debt.unit == 'USD':
                debt, debt_at = sec_debt.value, date.fromisoformat(sec_debt.end)
                st.caption(f'D contable: {debt/1e6:,.2f} M USD al {debt_at}; aproximación, no cotización de deuda.')
                st.link_button(f'Ver documento SEC de deuda · publicado {sec_debt.filing.filed}',sec_debt.filing.url)
            else:
                st.caption('N/D: deuda SEC compatible al cierre.')
        kd = kd_at = marginal_tax = usable = None
        kd_source = tax_basis = ''
        tax_enabled = False
        kinds = {'Pendiente':'','Marginal aportado con fuente':'marginal','Supuesto manual':'manual'}
        kd_kind = ''
        if debt is None or debt > 0:
            kd_kind = kinds[st.selectbox('Tipo de Kd para descontar',list(kinds),key=key+'_kk')]
            if kd_kind:
                value = st.number_input('Kd anual antes de impuestos (%)', value=None, min_value=0., max_value=100., step=.1,key=key+'_kd')
                kd = value/100 if value is not None else None
            if kd_kind == 'marginal':
                kd_at = st.date_input('Fecha del Kd aportado',value=None,max_value=as_of,key=key+'_kd_at')
                kd_source = st.text_input('Fuente de Kd aportada (bono, curva o nota)',max_chars=220,key=key+'_kd_src')
                st.caption('Usa una referencia en USD y representativa de financiación nueva. La app no verifica la fuente aportada.')
            tax_enabled = st.checkbox('Tengo base para aplicar un escudo fiscal en este supuesto', key=key+'_shield')
            if tax_enabled:
                rate = st.number_input('Tipo fiscal marginal supuesto (%)',min_value=0.,max_value=100.,value=None,key=key+'_t')
                part = st.number_input('Intereses cuyo ahorro se puede aprovechar (%)',min_value=0.,max_value=100.,value=None,key=key+'_share')
                tax_basis = st.text_input('Fuente y motivo de capacidad fiscal (supuesto al corte)',max_chars=240,key=key+'_ts')
                marginal_tax = rate/100 if rate is not None else None
                usable = part/100 if part is not None else None
                st.caption('Revisa beneficio fiscal esperado, límites a la deducción y horizonte. La app no verifica elegibilidad fiscal.')
            else:
                st.caption('Por defecto no se aplica escudo fiscal: Kd neto = Kd antes de impuestos.')
    equity_at = as_of if quote.cap_source == 'manual_at_cutoff' else quote.price_date
    resolved = resolve_wacc_inputs(reporting_currency=company.reporting_currency, cut=as_of,
        equity=quote.market_cap, equity_date=equity_at, debt=debt, debt_date=debt_at, debt_is_market=debt_kind == 'Valor de mercado aportado',
        kd=kd, kd_kind=kd_kind, kd_date=kd_at, kd_source=kd_source,
        tax_enabled=tax_enabled, marginal_tax=marginal_tax, usable_interest_share=usable, tax_basis=tax_basis)
    return resolved, (equity_at, debt_at, debt_kind, kd_kind, kd_at, tax_enabled, marginal_tax, usable, kd_source, tax_basis)


def render_wacc_provenance(company, inputs, metadata):
    with st.expander('WACC: datos, supuestos y fuentes', expanded=False):
        info = company.wacc_accounting
        st.markdown('**Datos contables publicados. No alimentan el WACC.**')
        if info.accounting_kd is not None:
            st.caption(f'Coste contable descriptivo: {info.accounting_kd:.2%}. Intereses del FY cerrado el '
                       f'{info.interest.end} ÷ deuda media de los cierres {info.opening_debt.end} y {info.closing_debt.end}. No es el coste de nueva deuda.')
            st.link_button('SEC · cierre inicial de la deuda',info.opening_debt.filing.url)
        else:
            st.caption('Coste contable descriptivo: N/D sin intereses y dos cierres de deuda comparables.')
        if info.observed_tax is not None:
            st.caption(f'Tipo efectivo observado: {info.observed_tax:.2%} (gasto fiscal ÷ resultado antes de impuestos, FY al '
                       f'{info.tax.end}). No es un tipo marginal ni acredita capacidad de deducción.')
        else:
            st.caption('Tipo efectivo observado: N/D sin gasto fiscal comparable y resultado positivo.')
        annual_filing = (info.interest or info.tax)
        if annual_filing:
            st.link_button(f'SEC · cuentas anuales publicadas el {annual_filing.filing.filed}',annual_filing.filing.url)
        if metadata is None:
            st.caption('Las tasas estimadas requieren datos de mercado y contables compatibles en USD.')
            return
        st.markdown('**Entradas de la estimación.**')
        if inputs.issue:
            st.info(f'WACC estimado N/D. {inputs.issue} El WACC manual sigue disponible.')
            return
        eq_at, d_at, d_kind, kd_kind, kd_at, enabled, tax, share, kd_source, tax_basis = metadata
        st.caption(f'E: {inputs.equity/1e6:,.2f} M USD al {eq_at}. D: {inputs.debt/1e6:,.2f} M USD al {d_at} · {d_kind}.')
        if eq_at != d_at:
            st.caption('E y D tienen fechas distintas. Los pesos combinan el valor de patrimonio más reciente con la deuda de la fecha indicada.')
        if inputs.debt == 0:
            st.caption('D = 0 en la base elegida: WACC = Ke; Kd y escudo fiscal no intervienen.')
        else:
            if kd_source and kd_kind == 'marginal':
                st.text(f"Fuente Kd aportada: {kd_source}")
            if enabled:
                st.text(f"Base fiscal aportada: {tax_basis}")
            desc = f'marginal aportado, al {kd_at} (fuente introducida por el usuario)' if kd_kind == 'marginal' else 'supuesto manual introducido para este corte'
            st.caption(f'Kd antes de impuestos: {inputs.kd:.2%} · {desc}.')
            label = (f'Tipo marginal supuesto {tax:.2%} × intereses utilizables {share:.2%} = ajuste efectivo {inputs.usable_tax_rate:.2%}.'
                     if enabled else 'Sin escudo fiscal: ajuste 0%.')
            st.caption(label)
