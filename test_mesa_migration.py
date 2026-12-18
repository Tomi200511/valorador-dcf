from datetime import date

from mesa_comparables import RATIOS, aligned, ratio
from mesa_scenario_data import _BALANCE, _FIELDS, projection_base
from mesa_sec_native import detail_options


def provision(taxonomy):
    ifrs = taxonomy=='ifrs-full'
    unit, form = ('EUR','20-F') if ifrs else ('USD','10-K')
    previous = dict(end='2024-12-31',filed='2025-02-01',accession='previous',form=form)
    annual = dict(end='2025-12-31',filed='2026-02-01',accession='annual',form=form)
    quarter = dict(end='2026-06-30',filed='2026-07-04',accession='quarter',form='10-Q')
    profile = dict(cik='0000000123',name='Valid Example',sic_code='3571',annual=[annual,previous],recent=[annual,previous] if ifrs else [quarter,annual,previous])
    values = dict(sales=100,ebit=20,profit=13,attributable=13,pbt=16,tax=3,da=4,capex=6,cfo=18,cfi=-8,cff=-5,cash=30,assets=220,liabilities=120,equity=100,inventory=12,receivables=9,payables=13,shares=5)
    data = {}
    for key, value in values.items():
        if ifrs and key=='liabilities':
            continue
        tag = _FIELDS[key][ifrs][0]
        units='shares' if key=='shares' else unit
        duration = key not in _BALANCE
        def fact(filing,start,end,v):
            return dict(form=filing['form'],filed=filing['filed'],accn=filing['accession'],end=end,val=v*1e6,**({'start':start} if duration else {}))
        rows=[fact(annual,'2025-01-01',annual['end'],value)]
        if not ifrs:
            rows.append(fact(quarter,'2026-01-01',quarter['end'],value*.6 if duration else value))
            # Include a standalone quarter that must never be annualized.
            if duration:
                rows.extend([fact(quarter,'2025-01-01','2025-06-30',value*.5),fact(quarter,'2026-04-01',quarter['end'],value*.25)])
        data[tag]={'units':{units:rows}}
    if ifrs:
        data['PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities']={'units':{unit:[dict(form=form,filed=annual['filed'],accn=annual['accession'],start='2025-01-01',end=annual['end'],val=1e6)]}}
    return {taxonomy:data},profile


def test_ttm_uses_annual_plus_ytd_less_matching_prior_not_a_quarter():
    facts, profile = provision('us-gaap')
    s=projection_base(facts,profile,today=date(2026,8,1))
    assert s['errors']==[] and s['ttm'] and s['base']['sales']==110
    assert s['base']['shares']==3 and s['start']=='2025-07-01'


def test_wrong_filing_instant_and_missing_working_capital_block_model():
    facts, profile = provision('us-gaap')
    cash=facts['us-gaap']['CashAndCashEquivalentsAtCarryingValue']['units']['USD'][1]
    cash['accn']='wrong'
    s=projection_base(facts,profile,today=date(2026,8,1))
    assert 'base' not in s and s['fields']['cash']['value'] is None
    assert any('Efectivo y equivalentes' in error for error in s['errors'])


def test_ifrs_exact_intangibles_and_balance_identity_are_disclosed():
    facts, profile = provision('ifrs-full')
    s=projection_base(facts,profile,today=date(2026,8,1))
    assert not s['errors'] and not s['ttm'] and s['base']['sales']==100 and s['base']['capex']==7
    assert s['base']['liabilities']==120 and 'identidad' in s['fields']['liabilities']['tag']


def test_comparison_alignment_and_ratio_do_not_fabricate_missing_data():
    a={'end':'2025-09-27','operating':10,'revenue':33,'net':4,'basis':{'net':'ProfitLossAttributableToOwnersOfParent'}}
    b={'end':'2025-12-31'}
    assert aligned(a,[{'end':'2024-12-31'},b])==b
    assert aligned({'end':'2026-09-26'},[b]) is None
    assert ratio(a,RATIOS[1]) is None and ratio(a,RATIOS[2]) is None
    assert abs(ratio(a,RATIOS[0])-1000/33)<1e-8


def test_appendix_only_accepts_real_edgar_report_names_and_sections():
    summary=b'<FilingSummary><MyReports><Report><ShortName>Debt - Future Principal Payments for Term Debt</ShortName><HtmlFileName>R64.htm</HtmlFileName><MenuCategory>Details</MenuCategory></Report><Report><ShortName>Summary of Net Revenues</ShortName><HtmlFileName>https://elsewhere.test/a</HtmlFileName><MenuCategory>Details</MenuCategory></Report></MyReports></FilingSummary>'
    assert detail_options(summary)==[('Debt - Future Principal Payments for Term Debt','R64.htm')]
