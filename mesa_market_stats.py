"""Independent company summary: structured EDGAR facts and user-supplied market inputs."""
from __future__ import annotations

import csv
from datetime import date, timedelta
from io import StringIO
from statistics import mean, variance, covariance

from mesa_sec_native import finite, sec_date
from sec_fundamentals import Filing, _balance

US_EXCHANGES = {'Nasdaq', 'NYSE', 'NYSE American'}
CSV_HEADER = ('date', 'ticker', 'open', 'high', 'low', 'close', 'volume', 'sp500_close')


def ratio(a, b, scale=1):
    if finite(a) and finite(b) and b > 0:
        result = a / b * scale
        return result if finite(result) else None
    return None


def _fact(tags, tag, unit, filing, end, start=None):
    vals = {x['val'] for x in tags.get(tag, {}).get('units', {}).get(unit, ())
            if x.get('accn') == filing['accession'] and x.get('form') == filing['form']
            and x.get('filed') == filing['filed'] and x.get('end') == end
            and (x.get('start') or None) == start and finite(x.get('val'))}
    return next(iter(vals)) if len(vals) == 1 else None


def _cover(facts, f):
    points = {x.get('end') for x in facts.get('dei', {}).get('EntityCommonStockSharesOutstanding', {}).get('units', {}).get('shares', ())
              if x.get('accn') == f['accession'] and sec_date(x.get('end')) and f['end'] <= x['end'] <= f['filed']}
    if points:
        end = max(points)
        v = _fact(facts.get('dei', {}), 'EntityCommonStockSharesOutstanding', 'shares', f, end)
        if finite(v) and v > 0:
            return v, end
    return None, None


def fundamentals(facts, profile, row, ticker, today, price_date=None):
    """Same filing/period for flow figures; comparable balance endpoints from that filing."""
    annual = [f for f in profile.get('annual', ()) if sec_date(f.get('filed')) and sec_date(f['filed']) <= today]
    if not annual or not row or row.get('url') != annual[0]['url']:
        return {}
    f = annual[0]
    end, start, currency = row['end'], row.get('start'), row.get('currency')
    if not currency or row.get('taxonomy') not in ('us-gaap', 'ifrs-full'):
        return {'filing': f}
    tags = facts.get(row['taxonomy'], {})
    us = row['taxonomy'] == 'us-gaap'
    basis = row.get('basis', {})
    std = lambda key: row[key] if key in basis and finite(row.get(key)) else None
    parent_equity_tag = 'StockholdersEquity' if us else 'EquityAttributableToOwnersOfParent'
    eps_tag = 'EarningsPerShareDiluted' if us else 'DilutedEarningsLossPerShare'
    prior_end = annual[1]['end'] if len(annual) > 1 and 350 <= (sec_date(end) - sec_date(annual[1]['end'])).days <= 380 else None
    get = lambda tag, close=end, unit=currency, opened=None: _fact(tags, tag, unit, f, close, opened)
    equity = get(parent_equity_tag)
    eps = get(eps_tag, unit=currency + '/shares', opened=start) if start else None
    dividend_tag = 'CommonStockDividendsPerShareDeclared' if us else 'DividendsPerShare'
    dividends = get(dividend_tag, unit=currency + '/shares', opened=start) if start else None
    if not finite(dividends) or dividends < 0:
        dividends = None
    last_assets, first_assets = get('Assets'), get('Assets', prior_end) if prior_end else None
    first_equity = get(parent_equity_tag, prior_end) if prior_end else None
    def avg(a, b):
        return mean((a, b)) if finite(a) and finite(b) and min(a, b) > 0 else None
    consolidated = std('net') if basis.get('net') == 'ProfitLoss' else None
    parent = std('parent_net')
    if consolidated is None and finite(parent) and prior_end:
        # When the issuer omits a separate consolidated profit concept, use net income
        # attributable to parent only if both same-filing balance endpoints reconcile
        # to parent equity with no reported minority balance.
        def fully_attributable(e):
            a, l, eq = get('Assets', e), get('Liabilities', e), get(parent_equity_tag, e)
            if not all(finite(x) for x in (a, l, eq)):
                return False
            return abs(a - l - eq) <= max(1, abs(a) * 1e-8)
        if fully_attributable(end) and fully_attributable(prior_end):
            consolidated = parent
    # A parent-only label is not substituted for group profit (or vice versa).
    payout = ratio(dividends, eps, 100)
    shares, shares_at, share_source = None, None, None
    close_shares = None
    if profile.get('tickers') == [ticker]:
        close_shares = get('CommonStockSharesOutstanding' if us else 'NumberOfSharesOutstanding', unit='shares')
        pool = {r['accession']: r for r in [f, *profile.get('recent', ())]
                if r['form'] in {'10-K', '10-Q', '20-F', '40-F'} and sec_date(r.get('filed'))
                and sec_date(r['filed']) <= today}
        # Don't use a later report's count for a supplied historical close.
        cutoff = price_date or today
        for item in sorted(pool.values(), key=lambda r: (r['filed'], r['end']), reverse=True):
            if sec_date(item['filed']) >= cutoff and price_date:
                continue
            value, at = _cover(facts, item)
            if not finite(value) and item['accession'] == f['accession']:
                value, at = close_shares, end
            if finite(value) and value > 0:
                shares, shares_at, share_source = value, at, item
                break
    if us:
        pref = get('PreferredStockValue')
        pref_count = get('PreferredStockSharesOutstanding', unit='shares')
        # Do not assign unallocated preferred equity to common shares.
        if finite(pref_count) and pref_count > 0 and (not finite(pref) or pref <= 0):
            equity = None
        elif finite(pref) and pref > 0 and finite(equity):
            equity -= pref
    book = ratio(equity, close_shares) if finite(equity) and equity > 0 else None
    cash = debt = None
    if us and currency == 'USD':
        cash_fact, debt_fact = _balance(facts, Filing(f['accession'], f['form'], end, f['filed'], f['url']))
        cash = cash_fact.value if cash_fact and cash_fact.value >= 0 else None
        debt = debt_fact.value if debt_fact and debt_fact.value >= 0 else None
    # Reported comparative per-share figures from the same filing, not cached historical EPS across a possible split.
    older_eps = None
    if sec_date(start):
        earlier = {(x.get('start'), x['end']) for x in tags.get(eps_tag, {}).get('units', {}).get(currency + '/shares', ())
                   if x.get('accn') == f['accession'] and sec_date(x.get('end')) and sec_date(x.get('start'))
                   and 700 <= (sec_date(end) - sec_date(x['end'])).days <= 760
                   and 350 <= (sec_date(x['end']) - sec_date(x['start'])).days <= 380}
        if len(earlier) == 1:
            prev_start, prev_end = next(iter(earlier))
            older_eps = get(eps_tag, prev_end, currency + '/shares', prev_start)
    eps_growth = ((eps / older_eps) ** .5 - 1) * 100 if finite(eps) and finite(older_eps) and min(eps, older_eps) > 0 else None
    if not finite(eps_growth) or abs(eps_growth) >= 10_000:
        eps_growth = None
    # ROE uses reported total parent equity before any preferred equity subtraction for P/B.
    return dict(filing=f, currency=currency, shares=shares, shares_at=shares_at, share_source=share_source,
                revenue=std('revenue'), net=std('net'), eps=eps, dividend=dividends, payout=payout,
                gross_margin=ratio(std('gross'), std('revenue'), 100), ebitda=std('ebitda'),
                roa=ratio(consolidated, avg(last_assets, first_assets), 100),
                roe=ratio(parent, avg(get(parent_equity_tag), first_equity), 100), book=book,
                cash=cash, debt=debt, historical_eps_growth=eps_growth)


def multiples(f, price, close_date, today, usd_security, single_listing=False):
    f_date = sec_date(f.get('filing', {}).get('filed'))
    if (not usd_security or f.get('currency') != 'USD' or not f_date or not close_date
            or not 0 <= (today - close_date).days <= 31 or close_date <= f_date
            or not finite(price) or price <= 0):
        return {}
    # Only the share-count and per-share measures that can be mapped to this listing.
    cap = price * f['shares'] if finite(f.get('shares')) and f['shares'] > 0 else None
    ev = cap + f['debt'] - f['cash'] if all(finite(x) for x in (cap, f.get('debt'), f.get('cash'))) else None
    return dict(cap=cap, per=ratio(price, f.get('eps')) if single_listing else None,
                pb=ratio(price, f.get('book')) if single_listing else None,
                ev_ebitda=ratio(ev, f.get('ebitda')) if finite(ev) and ev > 0 else None,
                yield_pct=ratio(f.get('dividend'), price, 100) if single_listing else None)


def _rsi(prices):
    if len(prices) < 15:
        return None
    returns = [b-a for a, b in zip(prices, prices[1:])]
    gains, losses = [max(x, 0) for x in returns], [max(-x, 0) for x in returns]
    g, l = mean(gains[:14]), mean(losses[:14])
    for gain, loss in zip(gains[14:], losses[14:]):
        g, l = (13*g+gain)/14, (13*l+loss)/14
    return 100 - 100/(1+g/l) if l else (100 if g else 50)


def market_csv(raw, ticker, today):
    """Parse an optional private OHLCV series using one split-adjusted price basis."""
    if not 0 < len(raw) <= 256_000:
        raise ValueError('Usa un CSV de hasta 250 KB.')
    data = {}
    try:
        table = csv.reader(StringIO(raw.decode('utf-8-sig'), newline=''), strict=True)
        if tuple(x.strip().lower() for x in next(table, ())) != CSV_HEADER:
            raise ValueError('La cabecera no coincide con la plantilla.')
        for r in table:
            dt = sec_date(r[0].strip()) if len(r) == len(CSV_HEADER) else None
            if not dt or dt > today or dt in data or dt.weekday() >= 5 or r[1].strip().upper() != ticker:
                raise ValueError('Revisa el ticker, las fechas futuras y las fechas duplicadas o no hábiles.')
            op, hi, lo, cl, vol = [float(x) for x in r[2:7]]
            b = float(r[7]) if r[7].strip() else None
            if not (all(finite(x) and 0 < x <= 1e10 for x in (op, hi, lo, cl)) and lo <= min(op, cl) <= max(op, cl) <= hi
                    and finite(vol) and 0 <= vol <= 1e15 and vol.is_integer() and (b is None or finite(b) and 0 < b <= 1e10)):
                raise ValueError('Usa precios positivos y rangos coherentes, volumen entero y punto decimal.')
            data[dt] = (op, hi, lo, cl, vol, b)
            if len(data) > 530:
                raise ValueError('Carga como máximo 530 sesiones.')
    except (csv.Error, UnicodeError) as e:
        raise ValueError('CSV inválido: usa comas y UTF-8.') from e
    if not data:
        raise ValueError('Añade datos, no solo la cabecera.')
    days = sorted(data)
    day = days[-1]
    op, hi, lo, close, volume, _ = data[day]
    prev = day - timedelta(days=365)
    trailing = [d for d in days if d >= prev]
    samples = [d for d in days if d >= day - timedelta(days=92)]
    yr_base = next((d for d in reversed(days) if prev-timedelta(days=7) <= d <= prev), None)
    weekly = all((a-b).days <= 7 for a,b in zip(trailing[1:], trailing))
    annual = yr_base is not None and len(trailing) >= 235 and weekly
    yr_return = (close/data[yr_base][3]-1)*100 if annual else None
    price_range = (min(data[d][2] for d in trailing), max(data[d][1] for d in trailing)) if annual else None
    vol3 = mean(data[d][4] for d in samples) if len(samples) >= 58 and (day-samples[0]).days >= 85 else None
    change, bench = [], []
    for a,b in zip(trailing, trailing[1:]):
        p, q = data[a], data[b]
        if p[5] and q[5]:
            change.append(q[3]/p[3]-1); bench.append(q[5]/p[5]-1)
    beta = covariance(change, bench)/variance(bench) if annual and len(bench) >= 225 and variance(bench) > 1e-12 else None
    rsi = _rsi([data[d][3] for d in days if (day-d).days <= 100])
    return dict(date=day, close=close, open=op, range=(lo, hi), year_range=price_range,
                volume=volume, vol3=vol3, yr_return=yr_return, beta=beta, rsi=rsi)
