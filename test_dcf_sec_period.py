"""Frozen, reduced CompanyFacts and submissions snapshots from two public SEC filers."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import pytest
from dcf_sec_period import select_dcf_period, historical_cagr

DATA=json.loads((Path(__file__).parent/'test_dcf_sec_period_fixtures.json').read_text())

def pick(ticker,as_of,custom=None):
    x=custom or DATA[ticker]
    return select_dcf_period(x['facts'],x['subs'],ticker,as_of=date.fromisoformat(as_of))


def test_aapl_fy_and_balance_at_same_close():
    ctx=pick('AAPL','2026-12-18')
    assert ctx.code=='FY_ALIGNED' and ctx.selected.mode=='FY'
    assert ctx.selected.end==ctx.cash.end==ctx.debt.end=='2026-09-26'
    assert ctx.selected.descriptive_cfo_less_capex==136_056_000_000
    assert ctx.closing_filing.filed=='2026-11-03'


def test_aapl_comparable_ytds_match_inside_10q_and_no_lookahead():
    before=pick('AAPL','2026-07-30'); after=pick('AAPL','2026-07-31')
    assert before.selected.end=='2026-03-28' and after.selected.end=='2026-06-27'
    assert before.cash.end==before.debt.end==before.selected.end
    assert after.code=='TTM_ALIGNED' and after.ttm.mode=='TTM'
    assert after.ttm.cfo==111_482_000_000+116_996_000_000-81_754_000_000
    assert after.ttm.capex==12_715_000_000+6_799_000_000-9_473_000_000
    assert after.ttm.descriptive_cfo_less_capex==136_683_000_000
    assert after.cash.end==after.debt.end==after.ttm.end
    assert max(x.filing.filed for x in before.ttm.cfo_refs+before.ttm.capex_refs)<='2026-07-30'
    assert [r.end for r in after.ttm.cfo_refs]==['2025-09-27','2026-06-27','2025-06-28']
    assert after.ttm.cfo_refs[-1].filing.accession==after.closing_filing.accession


def test_aapl_rejects_mixed_and_ambiguous_contexts():
    data=deepcopy(DATA['AAPL']); refs=data['facts']['facts']['us-gaap']['PaymentsToAcquirePropertyPlantAndEquipment']['units']['USD'];
    target=next(x for x in refs if x.get('accn')=='0000320193-26-000020' and x.get('end')=='2025-06-28')
    refs.append(dict(target,val=target['val']+1))
    result=pick('AAPL','2026-07-31',data)
    assert result.code=='TTM_COMPARABLE_UNAVAILABLE' and result.ttm is None
    assert result.selected.mode=='FY' and result.selected.end==result.cash.end==result.debt.end=='2025-09-27'


def test_missing_ttm_balance_keeps_fy_coherent():
    data=deepcopy(DATA['AAPL']); tags=data['facts']['facts']['us-gaap'];
    for k in ('CashCashEquivalentsAndShortTermInvestments','CashAndCashEquivalentsAtCarryingValue'):
        if k in tags: tags[k]['units']['USD']=[x for x in tags[k]['units']['USD'] if x.get('end')!='2026-06-27']
    result=pick('AAPL','2026-07-31',data)
    assert result.code=='TTM_BALANCE_UNAVAILABLE' and result.ttm is None
    assert result.selected.end==result.closing_filing.period==result.cash.end=='2025-09-27'


def test_ferrari_20f_ifrs_as_observed_without_6k_inference():
    ctx=pick('RACE','2026-12-18')
    assert ctx.code=='FY_ALIGNED' and ctx.ttm is None and ctx.closing_filing.form=='20-F'
    assert ctx.selected.end==ctx.cash.end==ctx.debt.end=='2025-12-31'
    assert ctx.selected.currency=='EUR' and ctx.selected.descriptive_cfo_less_capex==1_864_096_000
    assert ctx.cash.taxonomy==ctx.selected.cfo_refs[0].taxonomy=='ifrs-full'


def test_historical_cagr_52_53_fiscal_weeks_and_no_gaps_or_mixed_labels():
    tags=('CFO','CapEx')
    rows=[('2022-09-25','2023-09-30',tags,'USD',100),('2023-10-01','2024-09-28',tags,'USD',110),
          ('2024-09-29','2025-09-27',tags,'USD',121)]
    assert historical_cagr(rows)==pytest.approx(.10)
    assert historical_cagr(rows[::2]) is None
    for changed in [(('CFO','different CapEx'),'USD',110),(tags,'EUR',110),(tags,'USD',-100)]:
        assert historical_cagr([rows[0],(*rows[1][:2],*changed),rows[2]]) is None


def test_price_and_shares_availability_are_independent_from_valuation():
    from data_loader import align_reference_price
    cut=date(2026,12,18)
    build=lambda price,px,**kw: align_reference_price(price,px,as_of=cut,shares=100,shares_date='2026-10-23',shares_filed='2026-11-03',**kw)
    assert build(12,None).price is None and build(12,None).issue=='PRICE_DATE_INVALID'
    assert build(12,date(2026,12,19)).price is None
    assert build(12,date(2026,10,24)).price==12 and build(12,date(2026,10,24)).market_cap is None
    assert build(12,date(2026,11,3)).market_cap==1200
    assert build(None,None,manual_cap=1500).cap_source=='manual_at_cutoff'


def test_loader_uses_same_close_and_keeps_historic_flow_descriptive(monkeypatch):
    import data_loader
    x=DATA['AAPL']; monkeypatch.setattr(data_loader,'edgar_company',lambda ticker:(x['facts'],x['subs']))
    def no_live_fred(*args,**kwargs): raise AssertionError('Historical date must not query current FRED.')
    monkeypatch.setattr(data_loader.pdr,'DataReader',no_live_fred)
    d=data_loader.fetch_company_fundamentals('AAPL',as_of=date(2026,7,31))
    assert d.sec_period.selected.end==d.sec_period.cash.end==d.sec_period.debt.end=='2026-06-27'
    assert d.total_debt==d.sec_period.debt.value and d.cash_and_equivalents==d.sec_period.cash.value
    assert d.fcf_base==136_683_000_000 and d.historical_fcf['Year'].max()=='2025-09-27'
    assert d.annual_average_shares_fy=='2025-09-27' and d.rf_observation_date is None
    assert d.cost_of_debt_est==pytest.approx(d.rf_rate+.015)  # Do not divide annual interest by Jun balance.


def test_loader_manual_ifrs_keeps_the_original_currency_and_rejects_usd_prices(monkeypatch):
    import data_loader as d
    x=DATA['RACE']; monkeypatch.setattr(d,'edgar_company',lambda ticker:(x['facts'],x['subs']))
    def forbid_usd_factor(**_): raise AssertionError('USD factor cannot seed a non-USD DCF.')
    monkeypatch.setattr(d,'fetch_risk_free_rate',forbid_usd_factor)
    cut=date(2026,12,18)
    race=d.fetch_company_fundamentals('RACE',as_of=cut)
    assert race.currency==race.reporting_currency=='EUR'
    assert race.fcf_base==1_864_096_000 and race.sec_period.debt.unit=='EUR'
    assert race.total_debt==race.sec_period.debt.value and race.cash_and_equivalents==race.sec_period.cash.value
    assert not race.market_shares and race.rf_observation_date is None and race.historical_fcf.empty
    for ccy in ('EUR','GBP',None):
        q=d.align_reference_price(100,cut,as_of=cut,manual_cap=10_000,reporting_currency=ccy)
        assert q.issue=='CURRENCY_UNVERIFIED_OR_MISMATCH' and q.price is None and q.market_cap is None


def test_explicitly_unverified_us_gaap_period_allows_only_manual_basis(monkeypatch):
    import data_loader as d
    from dataclasses import replace
    x=DATA['AAPL']; monkeypatch.setattr(d,'edgar_company',lambda ticker:(x['facts'],x['subs']))
    native=pick('AAPL','2026-12-18')
    invalid=replace(native,selected=None,cash=None,debt=None,code='FY_UNAVAILABLE')
    monkeypatch.setattr(d,'select_dcf_period',lambda *a,**kw: invalid)
    company=d.fetch_company_fundamentals('AAPL',as_of=date(2026,12,18))
    assert company.currency=='USD' and company.reporting_currency is None
    assert d.align_reference_price(100,date(2026,12,17),as_of=date(2026,12,18),reporting_currency=company.reporting_currency).price is None
