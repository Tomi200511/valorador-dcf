"""Streamlit controls for DCF share basis and the common-equity bridge."""
from datetime import date
from dcf_equity_notes import verified_note

import streamlit as st

from dcf_equity import (BridgeContext, BridgeItem, Claim, LeasePolicy, NumberStatus,
                        ShareBasis, ShareObservation, ShareQuality, select_dilution)

CLAIM_LABELS={Claim.EXCESS_CASH:'Caja excedentaria (+)',Claim.NONOPERATING_ASSETS:'Otros activos no operativos (+)',
         Claim.DEBT:'Deuda financiera (−)',Claim.LEASES:'Arrendamientos tratados como financiación (−)',
         Claim.PREFERREDS:'Preferentes (−)',Claim.MINORITY:'Socios externos / minoritarios (−)',
         Claim.PENSIONS:'Déficit de pensiones (−)',Claim.OTHER_CLAIMS:'Otras reclamaciones no incluidas (−)'}


def render_dcf_equity_controls(company, as_of, is_fcff):
    ticker=company.ticker
    key=f'{ticker}_{as_of}'
    sh=()
    period=company.sec_period
    selected=period.selected if period else None
    f=period.closing_filing if period else None
    n=verified_note(ticker,f.accession,date.fromisoformat(selected.end),as_of,selected.currency) if f and selected else None
    if company.market_shares and company.market_shares_date and company.market_shares_filed:
        sh=(ShareObservation(company.market_shares,date.fromisoformat(company.market_shares_date),
                             date.fromisoformat(company.market_shares_filed),ticker,company.market_shares_url),)
    with st.expander('Acciones puntuales y puente a patrimonio',expanded=False):
        st.caption('Para valorar por acción se necesita un conteo puntual de la misma clase o de acciones económicamente equivalentes. El promedio anual diluido del BPA no se utiliza como denominador.')
        if sh:
            st.caption(f'SEC: {sh[0].value / 1e6:,.3f} M básicas · fecha {sh[0].as_at} · publicación {sh[0].available}. No mide la dilución.')
            if sh[0].source: st.link_button('Abrir el documento SEC del conteo',sh[0].source)
        choices=['Sin verificar','Diluidas puntuales (manual)']
        if sh:choices.append('Básicas SEC (provisional)')
        if n and n.disclosed_rsu_scenario:
            choices.append('Cierre SEC + RSU brutas (provisional)')
            st.caption(f'Nota al {n.close}: {n.ordinary_shares/1e6:,.3f} M de acciones básicas y {n.rsu/1e6:,.3f} M RSU pendientes. No se suman a las acciones de portada de otra fecha.')
            st.link_button('Abrir nota de retribución en acciones',n.source_shares)
        mode=st.radio('Base de acciones para el valor por acción',choices,key=f'p04_basis_{key}')
        manual=None
        if mode=='Diluidas puntuales (manual)':
            count=st.number_input('Acciones diluidas puntuales (millones)',min_value=.000001,value=None,step=1.,format='%.6f',key=f'p04_shares_{key}')
            measured=st.date_input('Fecha del conteo de acciones',value=None,max_value=as_of,key=f'p04_shares_measured_{key}')
            available=st.date_input('Fecha en que estuvo disponible el conteo',value=None,max_value=as_of,key=f'p04_shares_available_{key}')
            confirmed=st.checkbox('He revisado la clase y la dilución (opciones, RSU y convertibles); una conversión no se cuenta también en la deuda.',key=f'p04_confirm_s_{key}')
            if count is not None and measured and available and confirmed:
                manual=ShareObservation(count*1e6,measured,available,ticker,'Supuesto manual con fecha y clase confirmada')
        use_basic=False
        if mode=='Básicas SEC (provisional)':
            use_basic=st.checkbox('He revisado la clase. Acepto un cálculo provisional que puede sobrestimar el valor si hay dilución.',key=f'p04_basic_{key}')
        basis=select_dilution(sh,(),as_of=as_of,share_class=ticker,manual=manual,allow_basic_provisional=use_basic)
        if mode=='Cierre SEC + RSU brutas (provisional)' and st.checkbox('Supongo que todas las RSU declaradas se consolidan y no ajusto otras diluciones, impuestos ni compensaciones.',key=f'p04_rsu_{key}'):
            basis=ShareBasis(float(n.disclosed_rsu_scenario),ShareQuality.RSU_SCENARIO,n.close,(n.source_debt,n.source_shares))
        share_label={ShareQuality.RSU_SCENARIO:'Provisional: básicas de cierre más RSU brutas publicadas, no dilución total',ShareQuality.BASICAS:'Básicas SEC, provisional y sin dilución',ShareQuality.MANUAL:'Diluidas puntuales, supuesto manual',ShareQuality.DILUIDAS:'Diluidas puntuales verificadas',ShareQuality.MISSING:'N/D: falta conteo de acciones verificado'}[basis.basis]
        st.caption(share_label+(f' · fecha {basis.on}' if basis.count else ''))
        if not is_fcff:
            st.caption('FCFE: se obtiene patrimonio directamente. No se aplica este puente.')
            # A context sentinel enables partial output for missing shares; FCFE never calls it.
            return basis, share_label, BridgeContext((),company.currency,as_of,as_of,LeasePolicy.OPERATING)
        ref_date=date.fromisoformat(period.selected.end) if period and period.selected else None
        balance_date=st.date_input('Fecha común de las partidas del puente',value=ref_date,max_value=as_of,key=f'p04_balance_{key}')
        bridge_available=st.date_input('Fecha de disponibilidad de la última partida',value=None,max_value=as_of,key=f'p04_bridge_available_{key}')
        st.caption('Introduce magnitudes positivas en millones. La app aplica los signos de la tabla. No uses toda la caja SEC como excedente si parte es necesaria para operar. No dupliques inversiones ya incluidas en caja ni partidas incluidas en otra línea.')
        if period and period.selected and (period.cash or period.debt):
            for ref_label,ref in (('Caja y líquidos de referencia SEC, no equivale a caja excedentaria',period.cash),('Deuda SEC de referencia, revisa alcance y arrendamientos',period.debt)):
                if ref:
                    st.caption(f'{ref_label}: {ref.value/1e6:,.2f} M {ref.unit} · cierre {ref.end} · publicado {ref.filing.filed}.')
                    st.link_button(f'Abrir SEC: {ref.tag}',ref.filing.url)
        if n:
            st.caption(f'Nota SEC de {n.close}: pasivo de arrendamiento financiero {n.finance_lease/1e6:,.2f} M {n.currency}.'+
                       (f' Pasivo operativo separado: {n.operating_lease/1e6:,.2f} M {n.currency}.' if n.operating_lease is not None else ''))
            if n.lease_scope=='other_liabilities_not_in_term_debt':
                st.caption(f'Los dos saldos figuran en otros pasivos, no en los {n.recorded_debt/1e6:,.2f} M de deuda financiera publicada. Puedes mantener el pago operativo en FCFF y tratar solo el pasivo financiero como financiación. No añadas el pasivo dos veces.')
            else:
                st.caption('La nota de deuda incluye arrendamientos: no vuelvas a restarlos si la deuda del puente ya los contiene.')
            st.link_button('Abrir nota SEC de arrendamientos',n.source_leases)
        options=('Sin revisar','Pagos reflejados en el FCFF: no restar pasivo adicional','Financiación: pasivo incluido en deuda','Financiación: pasivo separado de deuda')
        convention=st.radio('Tratamiento explícito de los arrendamientos en el FCFF',options,key=f'p04_lease_policy_{key}')
        sep=convention==options[3]
        included=convention==options[2]
        policy=LeasePolicy.FINANCING if sep or included else (LeasePolicy.UNVERIFIED if convention==options[0] else LeasePolicy.OPERATING)
        vals={}
        for claim,label in CLAIM_LABELS.items():
            if claim==Claim.LEASES and not sep: continue
            vals[claim]=st.number_input(f'{label} · M {company.currency}',min_value=0.,value=None,step=100.,key=f'p04_{claim}_{key}')
        confirmed_na=st.checkbox('He revisado las demás partidas y los campos opcionales sin importe no aplican. Si una partida material es desconocida, deja esto sin marcar.',key=f'p04_na_{key}')
        confirmed_basis=st.checkbox('Los importes corresponden al mismo cierre, ya estaban disponibles al corte y no duplican partidas ni conversiones.',key=f'p04_basis_bridge_{key}')
    items=[]
    if balance_date and bridge_available and balance_date<=bridge_available<=as_of and convention!=options[0] and confirmed_basis:
        for claim,v in vals.items():
            if v is not None:
                items.append(BridgeItem(claim,v*1e6,company.currency,balance_date,bridge_available,NumberStatus.MANUAL,'Supuesto del usuario, disponible al corte'))
            elif confirmed_na and claim not in {Claim.DEBT,Claim.EXCESS_CASH,Claim.LEASES}:
                items.append(BridgeItem(claim,None,company.currency,balance_date,bridge_available,NumberStatus.NA,'Revisión manual','El usuario marcó la partida opcional como no aplicable'))
    ctx=BridgeContext(tuple(items),company.currency,balance_date or as_of,as_of,policy,included)
    return basis,share_label,ctx
