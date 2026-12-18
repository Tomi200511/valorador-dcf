from datetime import date

from streamlit.testing.v1 import AppTest

SOURCE = '''
from datetime import date
from types import SimpleNamespace
import streamlit as st
from dcf_equity_ui import render_dcf_equity_controls
c=SimpleNamespace(ticker='FIX',market_shares=12_000_000,market_shares_date='2026-10-23',
                  market_shares_filed='2026-11-03',market_shares_url='https://www.sec.gov/',currency='USD',sec_period=None)
basis,label,ctx=render_dcf_equity_controls(c,date(2026,11,3),st.checkbox('FCFF',value=True,key='is_fcff'))
r=ctx.apply(1e9)
st.session_state['observed']=(basis.count,basis.basis.value,r.equity_common,r.status)
'''


def test_manual_fcff_full_bridge_then_switch_to_fcfe_and_use_basic():
    app=AppTest.from_string(SOURCE).run()
    assert not app.exception
    assert app.session_state['observed']==(None,'missing',None,'INCOMPLETE')
    datekey='FIX_2026-11-03'
    app.radio(key=f'p04_lease_policy_{datekey}').set_value('Financiación: pasivo separado de deuda')
    app.radio(key=f'p04_basis_{datekey}').set_value('Diluidas puntuales (manual)').run()
    app.number_input(key=f'p04_shares_{datekey}').set_value(13.)
    app.date_input(key=f'p04_shares_measured_{datekey}').set_value(date(2026,10,23))
    app.date_input(key=f'p04_shares_available_{datekey}').set_value(date(2026,11,3))
    app.checkbox(key=f'p04_confirm_s_{datekey}').set_value(True)
    app.number_input(key=f'p04_excess_cash_{datekey}').set_value(100.)
    app.number_input(key=f'p04_financial_debt_{datekey}').set_value(200.)
    app.number_input(key=f'p04_lease_liabilities_{datekey}').set_value(30.)
    app.number_input(key=f'p04_minority_interests_{datekey}').set_value(10.)
    app.date_input(key=f'p04_balance_{datekey}').set_value(date(2026,9,26))
    app.date_input(key=f'p04_bridge_available_{datekey}').set_value(date(2026,11,3))
    app.checkbox(key=f'p04_basis_bridge_{datekey}').set_value(True).run()
    assert app.session_state['observed']==(13e6,'manual_point_in_time_assumption',None,'INCOMPLETE')
    app.checkbox(key=f'p04_na_{datekey}').set_value(True).run()
    assert not app.exception
    assert app.session_state['observed']==(13e6,'manual_point_in_time_assumption',860e6,'VALID')
    app.checkbox(key='is_fcff').set_value(False)
    app.radio(key=f'p04_basis_{datekey}').set_value('Básicas SEC (provisional)').run()
    app.checkbox(key=f'p04_basic_{datekey}').set_value(True).run()
    assert not app.exception
    assert app.session_state['observed'][:2]==(12e6,'basic_point_in_time_provisional')
    assert len(app.radio)==1
