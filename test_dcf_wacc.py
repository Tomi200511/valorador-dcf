from dataclasses import replace
from datetime import date
from math import isnan, nan

import pytest

from dcf_wacc import AccountingRates, calculate_wacc, resolve_wacc_inputs
from dcf_sec_period import FactRef
from sec_fundamentals import Filing, Metric

CUT = date(2026, 12, 18)
DEBT_AT = date(2026, 9, 26)


def inputs(**overrides):
    params = dict(reporting_currency='USD', cut=CUT, equity=80, equity_date=CUT, debt=20,
                  debt_date=DEBT_AT, kd=.04, kd_kind='manual')
    return resolve_wacc_inputs(**{**params, **overrides})


def calculate(x, ke=.10):
    return calculate_wacc(ke, x.kd, x.usable_tax_rate, x.equity, x.debt)


def test_wacc_no_tax_shield_by_default_and_partial_when_user_documents_capacity():
    assert calculate(inputs()) == pytest.approx((.088, .8, .2, .04))
    valid = inputs(tax_enabled=True, marginal_tax=.25, usable_interest_share=.5, tax_basis='Ejemplo condicional')
    assert valid.usable_tax_rate == .125
    assert calculate(valid) == pytest.approx((.087, .8, .2, .035))
    for attrs in ({}, {'marginal_tax':.25,'usable_interest_share':1},
                  {'marginal_tax':.25,'usable_interest_share':0,'tax_basis':'Ejemplo'}):
        assert inputs(tax_enabled=True, **attrs).issue


def test_missing_unknown_and_incoherent_capital_do_not_become_zero():
    for overrides in ({'kd':None},{'debt':None}, {'debt':-1}, {'debt':nan}, {'equity':0},
                      {'equity':None}, {'equity_date':None}, {'equity_date':date(2026,9,1)},
                      {'debt_date':date(2027,1,5)}, {'debt_is_market':True}, {'reporting_currency':'EUR'}):
        result = inputs(**overrides)
        assert result.issue and isnan(calculate(result)[0])
    assert not inputs(debt_is_market=True,debt_date=CUT).issue
    assert all(isnan(v) for v in calculate_wacc(.1,.04,.21,nan,0))


def test_explicit_zero_debt_and_marginal_source_conditions():
    x = inputs(debt=0, kd=None, kd_kind='', tax_enabled=True)
    wacc,e,d,kd = calculate(x)
    assert x.issue is None and (wacc,e,d)==(.10,1.0,0.0) and isnan(kd)
    assert inputs(kd_kind='marginal',kd_date=CUT).issue
    assert inputs(kd_kind='marginal',kd_source='Referencia',kd_date=date(2027,1,5)).issue
    assert not inputs(kd_kind='marginal',kd_source='Referencia',kd_date=CUT).issue


def test_descriptive_values_require_consistent_open_close_debt_and_positive_pretax():
    filing = Filing('a','10-K','2025-12-31','2026-02-01','fixture')
    prev = Filing('b','10-K','2024-12-31','2025-02-01','fixture')
    def debt(value, f):
        return FactRef(value,'Comparable debt','us-gaap','USD',None,f.period,f)
    def metric(value, basis):
        return Metric(value,basis,'2025-01-01',filing,filing.period)
    source = AccountingRates(metric(3,'interest'),metric(18,'tax'),metric(90,'pretax'),debt(50,prev),debt(100,filing))
    assert source.accounting_kd==pytest.approx(.04) and source.observed_tax==pytest.approx(.2)
    assert replace(source,opening_debt=None).accounting_kd is None
    assert replace(source,opening_debt=replace(source.opening_debt,tag='Other debt')).accounting_kd is None
    assert replace(source,pretax=metric(-20,'pretax')).observed_tax is None
