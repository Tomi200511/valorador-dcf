from dataclasses import replace
from datetime import date
import pytest
from dcf_equity import (BridgeItem,Claim,LeasePolicy,NumberStatus,PotentialDilution,ShareObservation,
                        ShareQuality,options_incremental,reconcile_equity,select_dilution)

D=date(2026,10,23); FILED=date(2026,11,3); CLASS='ordinary'; SRC='SEC fixture'
BASIC=ShareObservation(14_532_182_000,D,FILED,CLASS,SRC)

def test_cover_basis_is_not_an_eps_average_or_an_automatic_diluted_value():
    assert select_dilution([BASIC],[],as_of=date(2026,11,2),share_class=CLASS).count is None
    assert select_dilution([BASIC],[],as_of=FILED,share_class=CLASS).count is None
    r=select_dilution([BASIC],[],as_of=FILED,share_class=CLASS,allow_basic_provisional=True)
    assert r.count==14_532_182_000 and r.basis==ShareQuality.BASICAS


def test_options_methods_and_no_double_counting_convertibles():
    assert options_incremental(100,20,50)==pytest.approx(60)
    assert options_incremental(100,75,50)==0
    assert options_incremental(100,75,0) is None
    o=PotentialDilution('option',60,D,FILED,CLASS,SRC)
    r=select_dilution([BASIC],[o],as_of=FILED,share_class=CLASS,evidence_complete=True)
    assert r.count==BASIC.value+60 and r.basis==ShareQuality.DILUIDAS
    bad=replace(o,from_convertible=True,included_in_debt=True)
    assert select_dilution([BASIC],[bad],as_of=FILED,share_class=CLASS,evidence_complete=True).error=='CONVERTIBLE_DOUBLE_COUNT'
    assert select_dilution([BASIC],[o],as_of=FILED,share_class='different',evidence_complete=True).count is None


def test_same_day_competing_counts_or_zero_do_not_fabricate_dilution():
    other=replace(BASIC,value=BASIC.value-1)
    assert select_dilution([BASIC,other],[],as_of=FILED,share_class=CLASS).error=='BASIC_AMBIGUOUS'
    assert select_dilution([],[],as_of=FILED,share_class=CLASS,manual=replace(BASIC,value=0)).error=='MANUAL_INVALID'


def row(claim,amount=None):
    status=NumberStatus.PUBLICADO if amount is not None else NumberStatus.NA
    return BridgeItem(claim,amount,'USD',D,FILED,status,SRC,'No aplica, fixture' if amount is None else None)


def baseline(leases=None):
    vals={Claim.EXCESS_CASH:200,Claim.NONOPERATING_ASSETS:100,Claim.DEBT:500,Claim.MINORITY:100,Claim.LEASES:leases}
    return [row(c,vals.get(c)) for c in Claim]


def bridge(items,policy):
    return reconcile_equity(1000,items,currency='USD',balance_date=D,as_of=FILED,lease_policy=policy)


def test_bridge_with_minorities_and_two_explicit_lease_conventions():
    r=bridge(baseline(),LeasePolicy.OPERATING)
    assert r.equity_common==700 and r.adjusted_from_ev==-300 and r.status=='VALID'
    r=bridge(baseline(50),LeasePolicy.FINANCING)
    assert r.equity_common==650
    assert bridge(baseline(50),LeasePolicy.OPERATING).status=='DOUBLE_COUNT_LEASE'


def test_absent_or_wrong_currency_material_claim_retains_ev_but_no_equity():
    r=bridge([x for x in baseline() if x.claim!=Claim.DEBT],LeasePolicy.OPERATING)
    assert r.equity_common is None and r.status=='INCOMPLETE' and r.missing==('financial_debt',)
    mixed=[replace(x,currency='EUR') if x.claim==Claim.MINORITY else x for x in baseline()]
    r=bridge(mixed,LeasePolicy.OPERATING)
    assert r.equity_common is None and r.missing==('minority_interests',)
    none_without_evidence=[replace(x,materiality_reason=None) if x.claim==Claim.PENSIONS else x for x in baseline()]
    assert bridge(none_without_evidence,LeasePolicy.OPERATING).missing==('unfunded_pensions',)


def test_full_discount_preserves_ev_or_equity_for_partial_results_and_fcfe_ignores_bridge():
    from dcf_engine import compute_dcf, FlowType, build_sensitivity_matrix, valuation_snapshot
    from dcf_equity import BridgeContext
    ctx=BridgeContext(tuple(baseline(50)),'USD',D,FILED,LeasePolicy.FINANCING)
    missing=replace(ctx,items=tuple(i for i in ctx.items if i.claim is not Claim.DEBT))
    args=dict(fcf_base=100.,growth_rates=[0.]*5,cash=None,total_debt=None,diluted_shares=10.,current_price=100.)
    r=compute_dcf('base',ke=.10,wacc=.10,terminal_growth=0,bridge_context=ctx,**args)
    assert r.valid and r.enterprise_value==pytest.approx(1000) and r.equity_value==pytest.approx(650)
    assert r.intrinsic_value==pytest.approx(65)
    grid=build_sensitivity_matrix(**args,base_wacc=.10,base_g=0.,bridge_context=ctx)
    assert grid.iloc[3,3]==pytest.approx(r.intrinsic_value)
    partial=compute_dcf('base',ke=.10,wacc=.10,terminal_growth=0,bridge_context=missing,**args)
    assert not partial.valid and partial.enterprise_value==pytest.approx(1000)
    assert partial.equity_value is None and valuation_snapshot(partial)['intrinsic_value'] is None
    no_shares={**args,'diluted_shares':None}
    partial=compute_dcf('base',ke=.10,wacc=.10,terminal_growth=0,bridge_context=ctx,**no_shares)
    assert partial.equity_value==pytest.approx(650) and partial.intrinsic_value is None
    direct=compute_dcf('direct',ke=.10,wacc=.25,terminal_growth=0,bridge_context=missing,flow_type=FlowType.FCFE,**args)
    assert direct.valid and direct.enterprise_value is None and direct.intrinsic_value==pytest.approx(100)


def test_same_boundaries_for_balance_and_evidence_with_manual_share_dates():
    future=replace(BASIC,available=date(2026,11,4))
    assert select_dilution([],[],as_of=FILED,share_class=CLASS,manual=future).count is None
    stale=[replace(x,as_at=date(2026,10,22)) if x.claim==Claim.DEBT else x for x in baseline()]
    assert bridge(stale,LeasePolicy.OPERATING).missing==('financial_debt',)
    disclosed=(PotentialDilution('vesting',8,D,date(2026,11,4),CLASS,SRC),)
    r=select_dilution([BASIC],disclosed,as_of=FILED,share_class=CLASS,evidence_complete=True)
    assert r.count is None and r.error=='DILUTION_UNVERIFIED'


def test_reviewed_apple_and_ferrari_notes_live_figures_frozen_by_exact_close_and_filing():
    from dcf_equity_notes import verified_note,APPLE_FY26,FERRARI_FY25
    A=APPLE_FY26; F=FERRARI_FY25
    assert verified_note('AAPL',A.accession,A.close,date(2026,11,2),'USD') is None
    assert verified_note('AAPL',A.accession,D,FILED,'USD') is None
    assert verified_note('AAPL',A.accession,A.close,FILED,'EUR') is None
    assert verified_note('AAPL',A.accession,A.close,FILED,'USD').disclosed_rsu_scenario==14_674_664_000
    assert A.lease_scope=='other_liabilities_not_in_term_debt' and A.recorded_debt==80_111_000_000
    assert A.operating_lease+A.finance_lease==14_368_000_000
    assert F.lease_scope=='included_in_total_debt' and F.recorded_debt==2_884_220_000
    assert F.ordinary_shares==177_278_893 and F.reported_potential==195_419 and F.disclosed_rsu_scenario is None
