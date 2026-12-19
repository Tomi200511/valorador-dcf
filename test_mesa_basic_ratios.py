from math import nan

from mesa_basic_ratios import metrics

F = dict(end='2026-09-26', filed='2026-11-03', form='10-K', accession='earmarked-26-26', url='https://www.sec.gov/example.htm')
NUMS = dict(revenue=480, gross=235, operating=160, capex=9, operating_cash=145, fcf=136,
            assets=400, liabilities=300, cash=36)
ROW = dict(start='2025-09-28', end=F['end'], url=F['url'], currency='USD', taxonomy='us-gaap', basis={k:k for k in NUMS}, **NUMS)


def raw(a=None, b=None):
    def units(rows):
        return {'USD': [dict(end=F['end'], filed=F['filed'], form=F['form'], accn=F['accession'], **values) for values in rows]}
    return {'us-gaap': {'AssetsCurrent': {'units': units(a or [{'val':125}])},
                        'LiabilitiesCurrent': {'units': units(b or [{'val':100}])}}}


def test_values_and_formulas():
    result=metrics(ROW,F,raw())
    assert result == dict(gross=235/480*100, operating=160/480*100, cash_on_sales=145/480*100,
                          capex=9/480*100, fcf=136/480*100, cash_to_ebit=145/160,
                          cash_assets=36/400*100, liabilities=300/400*100, current=1.25)


def test_absent_mismatched_and_conflicting_values_are_nd():
    assert set(metrics(ROW,dict(F,url='other')).values()) == {None}
    assert set(metrics(dict(ROW,currency=None),F).values()) == {None}
    r=metrics(dict(ROW,basis={k:k for k in NUMS if k!='gross'}, revenue=0, liabilities=nan), F,
              raw(b=[{'val':100},{'val':101}]))
    assert all(r[k] is None for k in ('gross','operating','cash_on_sales','capex','fcf','liabilities','current'))
    assert r['cash_assets'] == 9
    assert metrics(dict(ROW, operating=-1, fcf=-12),F)['cash_to_ebit'] is None
    assert metrics(dict(ROW, operating=-1, fcf=-12),F)['fcf'] < 0


def test_balance_only_when_year_not_aligned_and_quarter_fact_not_used():
    result=metrics(dict(ROW,start='2026-07-01'),F,raw(a=[{'val':123,'start':'2026-07-01'}]))
    assert all(result[k] is None for k in ('operating','capex','cash_to_ebit','current'))
    assert result['liabilities']==75
