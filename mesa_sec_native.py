"""Bounded, read-only EDGAR source for the native company desk."""
from __future__ import annotations

from datetime import date
from html.parser import HTMLParser
from math import isfinite
from pathlib import Path
import json
import os
import re
import threading
from time import monotonic, sleep
from urllib.parse import quote
from xml.etree import ElementTree as ET

import requests
import streamlit as st

DATA = 'https://data.sec.gov'
SEC = 'https://www.sec.gov'
ANNUALS = {'10-K', '20-F', '40-F'}
ANNUAL_DOCS = ANNUALS | {x + '/A' for x in ANNUALS}
DOCS = ANNUAL_DOCS | {'10-Q', '10-Q/A', '8-K', '6-K'}
TICKER = re.compile(r'[A-Z0-9][A-Z0-9.-]{0,11}\Z')
CIK = re.compile(r'\d{1,10}\Z')
ACCESSION = re.compile(r'\d{10}-\d{2}-\d{6}\Z')
DOC = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,198}\.html?\Z')
REPORT = re.compile(r'R\d{1,4}\.html?\Z', re.I)
UNIT = re.compile(r'[A-Z]{3}\Z')
CONTACT = re.compile(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\Z')
_SEC_PATH = re.compile(r'https://(?:data\.sec\.gov/(?:submissions/CIK\d{10}(?:-submissions-\d{3})?\.json|api/xbrl/companyfacts/CIK\d{10}\.json)|www\.sec\.gov/Archives/edgar/data/\d{1,10}/\d{18}/(?:FilingSummary\.xml|R\d{1,4}\.html?))\Z', re.I)
_lock = threading.Lock()
_last = 0.0


def cik(value) -> str:
    s = str(value)
    if not CIK.fullmatch(s) or not int(s):
        raise ValueError('CIK no válido.')
    return s.zfill(10)


def sec_date(value) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _download(url, parser, *, limit=20_000_000, allow_primary_document=False):
    global _last
    # A caller cannot supply a provider, private URL, free-form path, or redirect.
    primary_document=allow_primary_document and bool(re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/[1-9]\d{0,9}/\d{18}/[a-zA-Z0-9][a-zA-Z0-9_.-]{0,198}\.html?',url)) and '..' not in url
    if not _SEC_PATH.fullmatch(url) and not primary_document:
        raise ValueError('Solo se admiten documentos públicos EDGAR compatibles.')
    contact = os.environ.get('SEC_CONTACT_EMAIL', '').strip()
    if not contact:
        try:
            contact = str(st.secrets.get('SEC_CONTACT_EMAIL', '')).strip()
        except (FileNotFoundError, KeyError):
            pass
    targets = [(url, 'Valorador DCF ' + contact)] if CONTACT.fullmatch(contact) else []
    # Same public transport used in the existing Mesa if direct SEC access is unavailable.
    if not primary_document:
        targets.extend([('https://proxy.cors.dev/' + url, 'Valorador-DCF'),
                        ('https://api.allorigins.win/raw?url=' + quote(url, safe=''), 'Valorador-DCF')])
    status = None
    for target, agent in targets:
        try:
            with _lock:
                sleep(max(0.0, .3 - (monotonic() - _last)))
                _last = monotonic()
            with requests.get(target, timeout=(3.2, 8), stream=True, allow_redirects=False,
                              headers={'User-Agent': agent, 'Accept': '*/*'}) as r:
                status = r.status_code
                if status != 200:
                    continue
                data = bytearray()
                for piece in r.iter_content(32768):
                    data.extend(piece)
                    if len(data) > limit:
                        raise ValueError('El documento excede el tamaño admitido.')
                return parser(bytes(data))
        except (requests.RequestException, ValueError, ET.ParseError, UnicodeError):
            continue
    raise ValueError('No se pudo leer este documento SEC' + (f' (última respuesta HTTP {status}).' if status and status != 200 else '.'))


def _as_json(raw, check):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not check(obj):
        raise ValueError('La respuesta no corresponde al emisor o documento solicitado.')
    return obj


@st.cache_data(show_spinner=False, max_entries=1)
def issuer_directory() -> list[dict]:
    """Use the existing, repository-vendored SEC issuer directory; no external accounts."""
    raw = Path(__file__).with_name('mesa_publica.html').read_text(encoding='utf-8')
    tail = raw.partition('const ISSUERS=')[2]
    rows, _ = json.JSONDecoder().raw_decode(tail)
    seen, out = set(), []
    for row in rows:
        ticker = row.get('ticker', '')
        try:
            ident = cik(row.get('cik_str'))
        except ValueError:
            continue
        if not TICKER.fullmatch(ticker) or ticker in seen:
            continue
        title = row.get('title', '')
        if not isinstance(title, str) or not title.strip():
            continue
        seen.add(ticker)
        out.append({'ticker': ticker, 'cik': ident, 'title': title.strip(), 'exchange': row.get('exchange') or ''})
    return out


def filing_rows(cols, ident, allowed=DOCS):
    if not isinstance(cols, dict):
        return []
    names = ('form', 'accessionNumber', 'reportDate', 'filingDate', 'primaryDocument')
    if not all(isinstance(cols.get(k), list) for k in names):
        return []
    result = []
    for i, (form, acc, end, filed, doc) in enumerate(zip(*(cols[k] for k in names))):
        if (form not in allowed or not ACCESSION.fullmatch(str(acc)) or not DOC.fullmatch(str(doc)) or '..' in str(doc)
                or not sec_date(filed) or (form in ANNUAL_DOCS and not sec_date(end)) or (sec_date(end) and end > filed)):
            continue
        root = f'{SEC}/Archives/edgar/data/{int(cik(ident))}/{acc.replace("-", "")}/'
        items = cols.get('items')
        detail = items[i] if isinstance(items, list) and i < len(items) and isinstance(items[i], str) else ''
        result.append(dict(form=form, accession=acc, end=end, filed=filed, url=root + doc, root=root, items=detail))
    return result


def _annual(rows):
    result = {}
    for row in sorted(rows, key=lambda f: (f['filed'], f['accession'])):
        if row['form'] in ANNUALS:
            result.setdefault(row['end'], row)
    return sorted(result.values(), key=lambda f: f['end'], reverse=True)


MAX_QUARTERS = 8


def quarterly_filings(rows):
    """Canonical original 10-Q plus the latest amendment for that exact end date."""
    originals = {}
    amendments = {}
    for f in sorted(rows, key=lambda r: (r['filed'], r['accession'])):
        end, filed = sec_date(f['end']), sec_date(f['filed'])
        if end is None or filed is None or end > filed:
            continue
        if f['form'] == '10-Q':
            originals.setdefault(f['end'], f)
        elif f['form'] == '10-Q/A':
            amendments[f['end']] = f
    return [dict(f, amendment=a if (a:=amendments.get(f['end'])) and a['filed'] >= f['filed'] else None)
            for f in sorted(originals.values(), key=lambda r:r['end'], reverse=True)[:MAX_QUARTERS]]


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=96)
def company(ident):
    ident = cik(ident)
    d = _download(f'{DATA}/submissions/CIK{ident}.json',
                  lambda raw: _as_json(raw, lambda x: cik(x.get('cik')) == ident and isinstance(x.get('filings'),dict)), limit=8_000_000)
    recent = filing_rows(d['filings'].get('recent'), ident)
    annual = _annual(recent)
    files = d['filings'].get('files', [])
    old = []
    if len(annual)<11:
        files = [x for x in files if isinstance(x,dict) and re.fullmatch(r'CIK'+ident+r'-submissions-\d{3}\.json',str(x.get('name')))]
        for archive in sorted(files, key=lambda x: str(x.get('filingTo','')), reverse=True)[:3]:
            try:
                historic = _download(f'{DATA}/submissions/{archive["name"]}', lambda raw: _as_json(raw, lambda x: isinstance(x.get('form'),list)), limit=8_000_000)
            except ValueError:
                # Current filings still usable; do not claim ten closures if historical SEC pages did not load.
                break
            old.extend(filing_rows(historic, ident, ANNUAL_DOCS))
            annual = _annual(recent+old)
            if len(annual)>=11:
                break
    addresses = d.get('addresses',{})
    address = addresses.get('business',{}) if isinstance(addresses,dict) else {}
    return dict(cik=ident, name=d.get('name'), sic=d.get('sicDescription'), sic_code=str(d.get('sic') or ''),
                location=', '.join(str(address.get(k)) for k in ('city','stateOrCountryDescription') if address.get(k)),
                tickers=d.get('tickers',[]), exchanges=d.get('exchanges',[]),
                recent=[f for f in recent if f['form'] in ANNUAL_DOCS or f['form'].startswith('10-Q') or f['form']=='8-K' and '2.02' in f['items'].replace(' ', '').split(',')][:22],
                annual=annual[:11], quarterly=quarterly_filings(recent), documents=sorted(recent+old,key=lambda x:x['filed'],reverse=True)[:24])


_MATCH = {
    'Resultados': re.compile(r'(?:statements? of (?:consolidated )?(?:operations|profit(?: or loss| and loss)?|earnings|income)|income statements?|profit and loss (?:accounts?|statements?))', re.I),
    'Balance': re.compile(r'balance sheets?|statements? of (?:consolidated )?financial position', re.I),
    'Flujos de caja': re.compile(r'cash[ -]?flows?', re.I),
}


def _summary_xml(raw: bytes):
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)', raw, re.I):
        raise ValueError('XML SEC incompatible.')
    root = ET.fromstring(raw)
    if root.tag != 'FilingSummary':
        raise ValueError('Índice EDGAR no reconocido.')
    return root.findall('./MyReports/Report')


def report_options(raw: bytes):
    reports = []
    for row in _summary_xml(raw):
        title = (row.findtext('ShortName') or '').strip()
        name = (row.findtext('HtmlFileName') or '').strip()
        if ((row.findtext('MenuCategory') or '').strip() != 'Statements' or not REPORT.fullmatch(name) or not title
                or re.search(r'parenthetical|unconsolidated|consolidating|supplement|\bnotes?\b|separate|schedules?',title,re.I)):
            continue
        reports.append((title,name))
    result = {}
    for kind, pattern in _MATCH.items():
        hit = [x for x in reports if pattern.search(x[0])]
        if kind == 'Resultados' and any('comprehensive' not in x[0].lower() for x in hit):
            hit = [x for x in hit if 'comprehensive' not in x[0].lower()]
        if any(re.search(r'\bconsolidated\b',x[0],re.I) for x in hit):
            hit = [x for x in hit if re.search(r'\bconsolidated\b',x[0],re.I)]
        # When the regulator lists multiple possibilities, keep their exact names and let the reader choose.
        result[kind] = hit
    return result


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=256)
def statement_index(root):
    return _download(root+'FilingSummary.xml',report_options,limit=1_000_000)


_DETAIL = re.compile(r'disaggregated (?:net )?(?:sales|revenue)|summary of net revenues|information by reportable segment|net revenues by geographic|net sales for countries|borrowings by nature and maturity|schedule of borrowings|future principal payments for term debt', re.I)


def detail_options(raw):
    result = []
    for row in _summary_xml(raw):
        title = (row.findtext('ShortName') or '').strip()
        name = (row.findtext('HtmlFileName') or '').strip()
        if row.findtext('MenuCategory') == 'Details' and REPORT.fullmatch(name) and len(title)<=250 and _DETAIL.search(title):
            result.append((title,name))
    return result[:12]


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=128)
def detail_index(root):
    return _download(root+'FilingSummary.xml',detail_options,limit=1_000_000)


class _RenderedStatement(HTMLParser):
    """Extract text cells of SEC-generated R*.htm, never active filing HTML."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.in_target = False
        self.done = False
        self.tables = 0
        self.suppress = []
        self.cells = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.done:
            return
        if self.suppress:
            if tag == self.suppress[-1]:
                self.suppress.append(tag)
            return
        if tag == 'table':
            if self.in_target:
                self.tables += 1
            elif 'report' in str(a.get('class','')).split():
                self.in_target, self.tables = True, 1
        if not self.in_target or self.tables != 1:
            return
        if tag in ('script','style','template') or (tag in ('div','span') and ('hidden' in a or re.search(r'display\s*:\s*none',str(a.get('style','')),re.I))):
            self.suppress.append(tag)
            return
        if tag == 'tr':
            self.cells, self.cell = [], None
        elif tag in ('td','th') and self.cells is not None:
            def span(key, maximum):
                val = str(a.get(key, '1'))
                return min(int(val),maximum) if val.isdecimal() and len(val)<4 and int(val)>0 else 1
            self.cell = ([],tag,span('colspan',30),span('rowspan',100))
        elif tag == 'br' and self.cell is not None:
            self.cell[0].append('\n')

    def handle_data(self, data):
        if self.in_target and self.tables == 1 and not self.suppress and self.cell is not None:
            self.cell[0].append(data)

    def handle_endtag(self, tag):
        if self.done or not self.in_target:
            return
        if self.suppress:
            if tag == self.suppress[-1]:
                self.suppress.pop()
            return
        if tag == 'table':
            self.tables -= 1
            if self.tables == 0:
                self.done = True
            return
        if self.tables != 1:
            return
        if tag in ('td','th') and self.cells is not None and self.cell is not None:
            words, celltag, col, row = self.cell
            text = '\n'.join(' '.join(line.split()) for line in ''.join(words).split('\n'))
            self.cells.append((text.strip(), celltag, col, row))
            self.cell = None
        elif tag == 'tr' and self.cells is not None:
            if any(cell[0] for cell in self.cells):
                self.rows.append(self.cells)
            self.cells = self.cell = None


def parse_table(raw):
    p = _RenderedStatement()
    p.feed(raw.decode('utf-8-sig',errors='replace'))
    p.close()
    if not p.done or not p.rows or len(p.rows)>550 or any(len(row)>30 for row in p.rows):
        raise ValueError('Tabla no compatible; utiliza el documento original.')
    return p.rows


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=192)
def statement_table(root, name):
    if not REPORT.fullmatch(name):
        raise ValueError('Identificador de tabla SEC no válido.')
    return _download(root+name, parse_table, limit=6_000_000)


# Comparable standard concepts. These only power the analytical view, not the literal statements.
_TAGS = {
    'revenue': ('RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax','Revenue'),
    'gross': ('GrossProfit',),
    'cost_of_sales': ('CostOfRevenue','CostOfGoodsAndServicesSold','CostOfSales'),
    'operating': ('OperatingIncomeLoss','ProfitLossFromOperatingActivities'),
    'net': ('ProfitLoss',),
    'parent_net': ('NetIncomeLoss','ProfitLossAttributableToOwnersOfParent'),
    'operating_cash': ('NetCashProvidedByUsedInOperatingActivities','CashFlowsFromUsedInOperatingActivities'),
    'capex': ('PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets','PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities'),
    'depreciation': ('DepreciationDepletionAndAmortization','DepreciationAndAmortisationExpense','AdjustmentsForDepreciationAndAmortisationExpense'),
    'cash': ('CashAndCashEquivalentsAtCarryingValue','CashAndCashEquivalents'),
    'assets': ('Assets',),
    'liabilities': ('Liabilities',),
    'equity': ('StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','Equity'),
    'debt': ('DebtAndCapitalLeaseObligations','LongTermDebtAndFinanceLeaseObligations','Borrowings'),
}
_INSTANT = {'cash','assets','liabilities','equity','debt'}


def finite(v):
    return not isinstance(v,bool) and isinstance(v,(float,int)) and isfinite(v)


def financial_series(facts, filings):
    result = []
    for f in filings:
        row = dict(end=f['end'], url=f['url'], currency=None, basis={}, start=None, taxonomy=None)
        end = sec_date(f['end'])
        if not end:
            continue
        order = ('us-gaap','ifrs-full') if f['form']=='10-K' else ('ifrs-full','us-gaap')
        for taxonomy in order:
            tags = facts.get(taxonomy,{})
            found, duration, instant = {}, {}, {}
            for key, synonyms in _TAGS.items():
                for tag in synonyms:
                    units = tags.get(tag,{}).get('units',{})
                    by = {}
                    for cur, obs in units.items():
                        if not UNIT.fullmatch(cur) or not isinstance(obs,list):
                            continue
                        for z in obs:
                            if (not isinstance(z,dict) or z.get('accn')!=f['accession'] or z.get('form')!=f['form']
                                    or z.get('filed') not in (None,f['filed']) or z.get('end')!=f['end'] or not finite(z.get('val'))):
                                continue
                            if key in _INSTANT:
                                if z.get('start'):
                                    continue
                                start = None
                            else:
                                start = sec_date(z.get('start'))
                                if not start or not 350 <= (end-start).days <= 380:
                                    continue
                            by.setdefault((cur,start),set()).add(z['val'])
                    if by:
                        found.setdefault(key,[]).append((tag,by))
            for key in ('revenue','operating','net','parent_net','operating_cash','gross'):
                for pair in (found[key][0][1] if key in found else {}):
                    duration[pair] = duration.get(pair,0)+1
            for key in ('assets','cash','equity','liabilities'):
                for cur,_ in (found[key][0][1] if key in found else {}):
                    instant[cur] = instant.get(cur,0)+1
            rank = sorted(duration,key=lambda p:(duration[p],instant.get(p[0],0)),reverse=True)
            if rank and (len(rank)==1 or (duration[rank[0]],instant.get(rank[0][0],0)) != (duration[rank[1]],instant.get(rank[1][0],0))):
                currency, start = rank[0]
            else:
                rank = sorted(instant,key=instant.get,reverse=True)
                currency, start = (rank[0],None) if rank and (len(rank)==1 or instant[rank[0]]!=instant[rank[1]]) else (None,None)
            if not currency:
                continue
            row.update(currency=currency, start=start.isoformat() if start else None, taxonomy=taxonomy)
            for key, candidates in found.items():
                if key not in _INSTANT and not start:
                    continue
                for tag,candidate in candidates:
                    hits = candidate.get((currency,None if key in _INSTANT else start))
                    if hits:
                        if len(hits)==1:
                            row[key] = next(iter(hits))
                            row['basis'][key] = tag
                        break
            break
        def val(k):
            return row.get(k)
        if not finite(val('gross')) and finite(val('revenue')) and finite(val('cost_of_sales')) and row['cost_of_sales']>=0:
            row['gross'] = row['revenue']-row['cost_of_sales']
            row['basis']['gross'] = ' - '.join(row['basis'][k] for k in ('revenue','cost_of_sales'))
        if finite(val('operating')) and finite(val('depreciation')) and row['depreciation']>=0:
            row['ebitda'] = row['operating']+row['depreciation']
            row['basis']['ebitda'] = ' + '.join(row['basis'][k] for k in ('operating','depreciation'))
        if finite(val('operating_cash')) and finite(val('capex')) and row['capex']>=0:
            row['fcf'] = row['operating_cash']-row['capex']
            row['basis']['fcf'] = ' - '.join(row['basis'][k] for k in ('operating_cash','capex'))
        if not finite(val('net')) and finite(val('parent_net')):
            row['net'] = row['parent_net']
            row['basis']['net'] = row['basis']['parent_net']
        if finite(val('revenue')) and row['revenue']>0:
            for metric in ('gross','operating','ebitda','net','fcf'):
                if finite(val(metric)):
                    row[metric+'_margin'] = 100*row[metric]/row['revenue']
                    row['basis'][metric+'_margin'] = row['basis'][metric]+' / '+row['basis']['revenue']
        result.append(row)
    return result


def rate(years, metric, periods):
    if len(years)<=periods:
        return None
    a, z = years[0], years[periods]
    if not a.get('currency') or not a.get('basis',{}).get(metric) or not finite(a.get(metric)) or not finite(z.get(metric)) or min(a[metric],z[metric])<=0:
        return None
    for i, y in enumerate(years[:periods+1]):
        if y.get('currency')!=a['currency'] or y.get('taxonomy')!=a['taxonomy'] or y.get('basis',{}).get(metric)!=a['basis'][metric] or not y.get('start'):
            return None
        if i and (sec_date(years[i-1]['start'])-sec_date(y['end'])).days!=1:
            return None
    return 100*((a[metric]/z[metric])**(1/periods)-1)


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=96)
def company_facts(ident):
    ident = cik(ident)
    raw = _download(f'{DATA}/api/xbrl/companyfacts/CIK{ident}.json',
                    lambda blob: _as_json(blob, lambda x: cik(x.get('cik'))==ident and isinstance(x.get('facts'),dict)))
    return raw['facts']


@st.cache_data(show_spinner=False, ttl=6*3600, max_entries=96)
def annual_series(ident, filings):
    return financial_series(company_facts(ident), filings)
