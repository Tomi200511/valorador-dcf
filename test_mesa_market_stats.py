from datetime import date, timedelta

import pytest

from mesa_market_stats import CSV_HEADER, fundamentals, market_csv, multiples
from mesa_market_stats_view import _column


F = dict(accession='a', form='10-K', end='2025-12-31', filed='2026-02-10', url='same')
START = '2025-01-01'
NOW = date(2026, 2, 16)


def _filing_data():
    facts = {'us-gaap': {}, 'dei': {}}
    def add(tag, unit, number, end=F['end'], start=None, ns='us-gaap', **change):
        values = facts[ns].setdefault(tag, {'units': {}})['units'].setdefault(unit, [])
        values.append({'accn': 'a', 'form': '10-K', 'filed': '2026-02-10', 'val': number, 'end': end, 'start': start} | change)
    add('EarningsPerShareDiluted', 'USD/shares', 5, start=START)
    add('EarningsPerShareDiluted', 'USD/shares', 1.25, end='2023-12-31', start='2023-01-01')
    add('EarningsPerShareDiluted', 'USD/shares', 99, start=START, accn='elsewhere')
    add('CommonStockDividendsPerShareDeclared', 'USD/shares', 1, start=START)
    add('StockholdersEquity', 'USD', 60)
    add('StockholdersEquity', 'USD', 40, end='2024-12-31')
    add('Assets', 'USD', 120)
    add('Assets', 'USD', 80, end='2024-12-31')
    add('Liabilities', 'USD', 60)
    add('Liabilities', 'USD', 40, end='2024-12-31')
    add('CommonStockSharesOutstanding', 'shares', 3)
    add('EntityCommonStockSharesOutstanding', 'shares', 4, end='2026-02-09', ns='dei')
    add('CashAndCashEquivalentsAtCarryingValue', 'USD', 10)
    add('DebtAndCapitalLeaseObligations', 'USD', 40)
    row = {'taxonomy':'us-gaap', 'end':F['end'], 'start':START, 'currency':'USD', 'url':'same', 'basis':{
        'net':'NetIncomeLoss','parent_net':'NetIncomeLoss','gross':'GrossProfit','revenue':'Revenues','ebitda':'calculated'},
        'net':15, 'parent_net':15, 'revenue':55, 'gross':30, 'ebitda':25}
    profile = dict(annual=[F, {'end':'2024-12-31', 'filed':'2025-02-03'}], tickers=['ABC'])
    return facts, row, profile


def test_filed_period_earnings_dividends_holdings_and_multiples():
    facts, row, profile = _filing_data()
    out = fundamentals(facts, profile, row, 'ABC', NOW, date(2026, 2, 13))
    assert out['eps'] == 5 and out['payout'] == 20 and out['historical_eps_growth'] == 100
    assert out['book'] == 20 and out['roa'] == 15 and out['roe'] == 30
    assert out['shares'] == 4 and out['shares_at'] == '2026-02-09'
    v = multiples(out, 25, date(2026,2,13), NOW, True, True)
    assert v == dict(cap=100, per=5, pb=1.25, ev_ebitda=5.2, yield_pct=4)
    assert not multiples(out, 25, date(2026, 2, 10), NOW, True, True)
    assert not multiples(out, 25, date(2026, 2, 17), NOW, True, True)
    assert not multiples(out | {'currency':'EUR'}, 25, date(2026,2,13), NOW, True, True)


def test_class_mismatch_ambiguity_and_negative_denominators():
    facts, row, profile = _filing_data()
    profile['tickers'].append('ABC.A')
    p = facts['us-gaap']['EarningsPerShareDiluted']['units']['USD/shares']
    p.append(p[0] | {'val': -5})
    out = fundamentals(facts, profile, row, 'ABC', NOW)
    assert out['shares'] is out['book'] is out['historical_eps_growth'] is out['payout'] is None
    assert all(x is None for x in multiples(out, 25, date(2026,2,13), NOW, True, False).values())
    assert multiples(out | {'eps':-2,'ebitda': -1}, 25, date(2026,2,13), NOW, True, True)['per'] is None
    assert not fundamentals(facts, profile, row | {'url':'different'}, 'ABC', NOW)


def test_market_series_requires_enough_history_and_valid_inputs():
    header = ','.join(CSV_HEADER) + '\n'
    days = [NOW - timedelta(days=k) for k in range(380, 0, -1) if (NOW-timedelta(days=k)).weekday() < 5]
    rows = [f'{d},ABC,{100+i},{101+i},{99+i},{100+i},{1000+i},{100+i}' for i,d in enumerate(days)]
    data = market_csv((header+'\n'.join(rows)).encode(), 'ABC', NOW)
    assert data['date'] == days[-1] and data['rsi'] == 100 and data['beta'] == pytest.approx(1)
    assert data['volume'] > data['vol3'] and data['year_range'] and data['yr_return'] > 0
    short = market_csv((header+'\n'.join(rows[-10:])).encode(), 'ABC', NOW)
    assert short['year_range'] is short['rsi'] is short['beta'] is None
    for malformed in (rows[-1].replace('ABC','ZZZ'), rows[-1]+'\n'+rows[-1], rows[-1].replace(str(days[-1]),str(NOW+timedelta(days=1)))):
        with pytest.raises(ValueError):
            market_csv((header+malformed).encode(),'ABC',NOW)


def test_html_is_responsive_content_material_without_raw_external_markup():
    markup = _column('<script>', [('Precio','<i>'),('Payout',None)])
    assert '<script>' not in markup and '<i>' not in markup
    assert 'data-missing>N/D' in markup
