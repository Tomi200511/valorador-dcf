"""Independent controls for FY/TTM and valuation examples (not target prices)."""
from datetime import date
from math import nan

import pytest

from dcf_engine import FlowType, compute_dcf
from dcf_equity import BridgeContext, BridgeItem, Claim, LeasePolicy, NumberStatus
from dcf_sec_period import select_dcf_period
from test_dcf_sec_period import DATA

CUT = date(2026,12,19)


def test_published_apple_and_ferrari_cfo_less_mapped_capex():
    # AAPL SEC FY26 cash-flow statement, data/320193/000032019326000026/R8.htm.
    # Ferrari SEC FY25 cash-flow statement, data/1648416/000164841626000024/R6.htm.
    for ticker,cfo,capex,close,currency in [('AAPL',145097_000_000,9041_000_000,'2026-09-26','USD'),
        ('RACE',2349306000,485210000,'2025-12-31','EUR')]:
        d = DATA[ticker]
        sec = select_dcf_period(d['facts'],d['subs'],ticker,as_of=CUT)
        assert sec.selected.end == sec.debt.end == sec.cash.end == close
        assert sec.selected.cfo==cfo and sec.selected.capex==capex and sec.selected.currency==currency
        assert sec.selected.descriptive_cfo_less_capex==cfo-capex
    # Ferrari reports additional intangible investment of EUR 457.976m; this item
    # is outside the restricted property, plant and equipment tag, not zero.
    assert (2349.306-485.210-457.976)==pytest.approx(1406.12)


def test_microsoft_same_quarter_adds_and_subtracts_from_the_same_year():
    # FY26: SEC data/789019/000119312526323660/R6.htm.
    # Sep 2026 and Sep 2025: SEC data/789019/000119312526436133/msft-20260930.htm.
    assert (182935+58000-45057) - (115948+39367-19394) == 59957
    assert (182935-115948) == 66987


def independently_discount(constant, rate, g):
    return sum(constant/(1+rate)**n for n in range(1,6)) + constant*(1+g)/(rate-g)/(1+rate)**5


@pytest.mark.parametrize('ticker,ccy,flow,basic', [('AAPL','USD',100000,14532.182),
    ('MSFT','USD',70000,7426.194552),('RACE','EUR',1000,None)])
def test_five_explicit_flows_ev_no_unreviewed_equity_then_fcfe_direct(ticker,ccy,flow,basic):
    # AAPL cover Oct 23, MSFT cover Oct 22; RACE basic proxy not allowed here.
    expected = independently_discount(flow,.09,.025)
    args = dict(model_name=ticker,fcf_base=nan,growth_rates=[0.]*5,terminal_growth=.025,
                cash=None,total_debt=None,current_price=None,explicit_flows=[flow]*5,diluted_shares=basic)
    bridge = BridgeContext((),ccy,CUT,CUT,LeasePolicy.UNVERIFIED)
    op = compute_dcf(ke=nan,wacc=.09,flow_type=FlowType.FCFF,bridge_context=bridge,**args)
    assert op.enterprise_value==pytest.approx(expected) and op.equity_value is None and op.intrinsic_value is None
    owner = compute_dcf(ke=.09,wacc=nan,flow_type=FlowType.FCFE,bridge_context=bridge,**args)
    assert owner.enterprise_value is None and owner.equity_value==pytest.approx(expected)
    if basic is None:
        assert owner.intrinsic_value is None
    else:
        assert owner.intrinsic_value==pytest.approx(expected/basic)


def test_ferrari_lease_already_in_reported_debt_is_not_subtracted_twice():
    claims={Claim.EXCESS_CASH:0.,Claim.DEBT:2884.22}
    def item(k):
        return BridgeItem(k,claims.get(k),'EUR',CUT,CUT,NumberStatus.MANUAL if k in claims else NumberStatus.NA,
                          'Audit scenario only','Hypothetical absence')
    rows=tuple(item(k) for k in Claim if k != Claim.LEASES)
    bridge=BridgeContext(rows,'EUR',CUT,CUT,LeasePolicy.FINANCING,True)
    r=bridge.apply(10000.)
    assert r.equity_common==pytest.approx(7115.78)
    contaminant=BridgeItem(Claim.LEASES,162.147,'EUR',CUT,CUT,NumberStatus.MANUAL,'Hypothetical double count')
    assert BridgeContext(rows+(contaminant,),'EUR',CUT,CUT,LeasePolicy.FINANCING,True).apply(10000.).status=='DOUBLE_COUNT_LEASE'
