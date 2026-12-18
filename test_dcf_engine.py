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


@pytest.mark.parametrize('rate,g,flow,code', [
    (0,-.02,100,'RATE_INVALID'), (inf,.02,100,'RATE_INVALID'), (nan,0,100,'RATE_INVALID'),
    (.08,nan,100,'G_INVALID'), (.08,-1,100,'G_INVALID'), (.08,.08,100,'RATE_NOT_ABOVE_G'),
    (.08,.10,100,'RATE_NOT_ABOVE_G'), (.08,.02,0,'TERMINAL_FLOW_NONPOSITIVE'),
    (.08,.02,-100,'TERMINAL_FLOW_NONPOSITIVE'), (.08,.02,inf,'NONFINITE_VALUE'),
    (1.0,.9,1e308,'NONFINITE_VALUE'), (.08,.079,1e308,'NONFINITE_VALUE'),
])
def test_terminal_error_is_explicit_and_never_a_value(rate,g,flow,code):
    from dcf_engine import validate_gordon
    result=validate_gordon(rate,g,flow)
    assert not result.valid and result.error_code==code
    assert result.flow_6 is None and result.value_at_5 is None


def test_moderately_negative_growth_has_positive_terminal():
    from dcf_engine import validate_gordon
    result=validate_gordon(.08,-.02,100)
    assert result.valid and result.flow_6==pytest.approx(98) and result.value_at_5==pytest.approx(980)


def test_independent_reference_csv():
    import csv
    from pathlib import Path
    rows=Path(__file__).parent/'test_dcf_reference.csv'
    for row in csv.DictReader(rows.open(newline='')):
        r=evaluate(flow_type=row['flow_type'],wacc=float(row['rate']),ke=float(row['rate']),terminal_growth=float(row['g']),
                   explicit_flows=list(map(float,row['flows'].split(';'))),cash=float(row['cash']),
                   total_debt=float(row['debt']),diluted_shares=float(row['shares']))
        assert r.valid, row['case']
        for observed, key in [(r.terminal_value,'terminal'),(r.enterprise_value,'ev'),(r.equity_value,'equity'),(r.intrinsic_value,'value')]:
            expected=row[key]
            assert observed==pytest.approx(float(expected),rel=1e-9,abs=1e-8) if expected else observed is None
        if row['case']=='firm-underwater':
            assert r.error_code is None and r.warnings and r.equity_value<0 and r.intrinsic_value==0


@pytest.mark.parametrize('kwargs,code', [({'flow_type':'FCL'},'FLOW_TYPE_INVALID'), ({'explicit_flows':42},'FLOW_INVALID'),
    ({'explicit_flows':[1,2,3,4,5,6]},'FLOW_INVALID'), ({'explicit_flows':'12345'},'FLOW_INVALID'),
    ({'growth_rates':None},'FLOW_INVALID'), ({'fcf_base':10**500},'FLOW_INVALID'), ({'diluted_shares':True},'SHARES_INVALID'),
    ({'cash':None},'BRIDGE_INCOMPLETE'), ({'fcf_base':1e308,'growth_rates':[2]*5},'NONFINITE_VALUE'),
    ({'diluted_shares':1e-320},'NONFINITE_VALUE')])
def test_invalid_inputs_have_no_financial_output_even_when_serialized(kwargs,code):
    import json
    from dcf_engine import valuation_snapshot
    r=evaluate(**kwargs)
    snapshot=json.loads(json.dumps(valuation_snapshot(r),allow_nan=False))
    assert not r.valid and snapshot['error_code']==code
    keys=('terminal_value','enterprise_value','equity_value','intrinsic_value')
    assert all(snapshot[k] is None and getattr(r,k) is None for k in keys)
    comparison=build_comparison_table([r])
    assert comparison.loc[0,'Valor Intrínseco']=='N/D'
    assert comparison.loc[0,'Equity Value']=='N/D'


@pytest.mark.parametrize('mode',list(FlowType))
def test_each_cell_matches_direct_engine_and_has_same_failure_reason(mode):
    rate=.08; g=.079; dr=.004; dg=.003
    grid=build_sensitivity_matrix(fcf_base=100.,growth_rates=[0.]*5,base_wacc=rate,base_g=g,cash=25.,total_debt=100.,
                                  diluted_shares=10.,current_price=90.,wacc_step=dr,g_step=dg,flow_type=mode)
    assert grid.shape==(7,7)
    for i in range(7):
        for j in range(7):
            r=evaluate(flow_type=mode,ke=rate+(i-3)*dr,wacc=rate+(i-3)*dr,terminal_growth=g+(j-3)*dg)
            if r.valid:
                assert grid.iat[i,j]==pytest.approx(r.intrinsic_value,rel=1e-9)
            else:
                assert np.isnan(grid.iat[i,j])
            assert grid.attrs['error_codes'][i][j]==r.error_code


def test_sensitivity_preserves_cells_when_rounding_labels_collide():
    grid=build_sensitivity_matrix(100.,[0.]*5,.08,.02,25.,100.,10.,90.,wacc_step=1e-8,g_step=1e-8)
    assert grid.shape==(7,7) and grid.index.is_unique and grid.columns.is_unique
    assert np.unique(grid.to_numpy()).size==49
    assert np.isfinite(grid.to_numpy()).all()
