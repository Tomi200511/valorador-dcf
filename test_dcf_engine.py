from math import nan, inf

import numpy as np
import pytest

from dcf_engine import FlowType, build_comparison_table, build_sensitivity_matrix, compute_dcf


BASE = dict(model_name='fixture', fcf_base=100., growth_rates=[0.]*5, ke=.10, wacc=.08,
            terminal_growth=0., cash=25., total_debt=100., diluted_shares=10., current_price=90.)


def evaluate(**kw):
    return compute_dcf(**(BASE | kw))


def test_firm_constant_perpetuity_reconciles_to_100_over_wacc_and_then_bridge():
    r = evaluate(ke=nan)  # preserves WACC manual without a Ke quote
    assert r.valid and r.discount_rate==.08
    assert r.enterprise_value==pytest.approx(100/.08)
    assert r.equity_value==pytest.approx(100/.08+25-100)
    assert r.intrinsic_value==pytest.approx(117.5)
    assert len(r.projections)==5


def test_equity_constant_perpetuity_uses_ke_and_never_adds_cash_subtracts_debt():
    r = evaluate(flow_type=FlowType.FCFE, cash=nan, total_debt=nan, wacc=-.1)
    assert r.valid and r.discount_rate==.10 and r.enterprise_value is None
    assert r.equity_value==pytest.approx(100/.10) and r.intrinsic_value==pytest.approx(100)
    df=build_comparison_table([r]); assert df.loc[0,'Enterprise Value']=='No aplica'
    assert df.loc[0,'Tasa aplicada']=='Ke 10.00%'


@pytest.mark.parametrize('adjustments',[
    {'fcf_base':-100}, {'fcf_base':0}, {'wacc':0,'terminal_growth':-.02}, {'wacc':.02,'terminal_growth':.02},
    {'wacc':.01,'terminal_growth':.02}, {'wacc':nan}, {'terminal_growth':nan}, {'terminal_growth':-1},
    {'diluted_shares':0}, {'diluted_shares':nan}, {'fcf_base':inf}, {'cash':nan}, {'total_debt':-1},
    {'growth_rates':[.1]*4}, {'growth_rates':[nan]*5}, {'growth_rates':[-1.1]*5},
    {'explicit_flows':[12,15,16,17,0]}, {'explicit_flows':[12,15,16,17,inf]},
    {'flow_type':FlowType.FCFE,'ke':0,'terminal_growth':-.02},
])
def test_invalid_gordon_and_inputs_never_return_valid_investment_value(adjustments):
    r = evaluate(**adjustments)
    assert not r.valid and r.intrinsic_value is None and r.error_message


def test_explicit_recovery_allows_early_negative_cash_but_positive_terminal():
    flows=[-50,-30,0,10,125]; r=evaluate(explicit_flows=flows, fcf_base=nan,terminal_growth=-.02)
    assert r.valid and r.projections['FCF_Proyectado'].tolist()==flows
    assert r.terminal_value==pytest.approx(125*.98/(.08+.02))
    assert r.projections['Crecimiento'].isna().iloc[:4].all()


def test_both_sensitivity_centers_equal_engine_and_invalid_cells_stay_nan():
    for mode in FlowType:
        rate=BASE['wacc'] if mode is FlowType.FCFF else BASE['ke']
        opts=dict(fcf_base=100,growth_rates=[0]*5,base_wacc=rate,base_g=rate-.002,cash=25,total_debt=100,diluted_shares=10,current_price=0,flow_type=mode)
        grid=build_sensitivity_matrix(**opts)
        assert grid.shape==(7,7) and grid.index.name==f'{mode.rate_label} / g'
        assert grid.iloc[3,3]==pytest.approx(evaluate(flow_type=mode,terminal_growth=rate-.002).intrinsic_value)
        assert np.isnan(grid.iloc[0,-1])
        assert build_sensitivity_matrix(**(opts|{'explicit_flows':[-5]*5})).isna().all().all()


def test_price_is_optional_and_does_not_imply_zero_or_margin_of_safety():
    r=evaluate(current_price=0,total_debt=0)
    assert r.valid and r.margin_of_safety_pct is None and r.upside_pct is None
