"""As-of accounting context for DCF only; no imports or state from Mesa."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite
from sec_fundamentals import Filing, _balance, _iso, _recent

US='us-gaap'; IFRS='ifrs-full'
ANNUAL={'10-K','10-K/A','20-F','20-F/A'}; QUARTER={'10-Q','10-Q/A'}
MAPPINGS={US:{'cfo':('NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'),
              'capex':('PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets')},
          IFRS:{'cfo':('CashFlowsFromUsedInOperatingActivities',),
                'capex':('PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities',)}}
CURRENCIES=('USD','EUR','GBP','CAD','JPY','CHF','AUD','SEK','DKK','NOK')

@dataclass(frozen=True)
class FactRef:
    value: float
    tag: str
    taxonomy: str
    unit: str
    start: str|None
    end: str
    filing: Filing

@dataclass(frozen=True)
class FlowPeriod:
    mode: str
    start: str
    end: str
    currency: str
    cfo: float
    capex: float
    cfo_refs: tuple[FactRef,...]
    capex_refs: tuple[FactRef,...]

    @property
    def descriptive_cfo_less_capex(self) -> float:
        return self.cfo-self.capex

@dataclass(frozen=True)
class DcfPeriod:
    as_of: date
    latest_annual: FlowPeriod | None
    ttm: FlowPeriod | None
    selected: FlowPeriod | None
    closing_filing: Filing | None
    cash: FactRef | None
    debt: FactRef | None
    code: str


def _day(s): return date.fromisoformat(s)


def _unique_facts(facts, filing: Filing, taxonomy, tag, unit)->tuple[FactRef,...]:
    options=facts.get(taxonomy,{}).get(tag,{}).get('units',{}).get(unit,[])
    values={}
    for rec in options:
        if rec.get('accn')!=filing.accession or rec.get('filed')!=filing.filed:
            continue
        end,start,value=rec.get('end'),rec.get('start'),rec.get('val')
        if not _iso(end) or start is not None and (not _iso(start) or start>end) or end>filing.period:
            continue
        if isinstance(value,bool) or not isinstance(value,(int,float)):
            continue
        try:
            if not isfinite(value): continue
        except OverflowError:
            continue
        ref=FactRef(float(value),tag,taxonomy,unit,start,end,filing)
        values[(start,end,ref.value)]=ref
    return tuple(values.values())


def _only(refs):
    refs=tuple(refs)
    return refs[0] if len(refs)==1 else None


def _bal(facts,filing,taxonomy,ccy):
    if taxonomy==US and ccy=='USD':
        # Keep the existing provisional debt/cash convention until the separate bridge step.
        refs=_balance(facts,filing)
        return tuple(FactRef(r.value,r.basis,US,ccy,None,filing.period,filing) if r and r.value>=0 and isfinite(r.value) else None for r in refs)
    if taxonomy==IFRS:
        def get(tag):
            r=_only(x for x in _unique_facts(facts,filing,IFRS,tag,ccy) if x.end==filing.period and x.start is None)
            return r if r and r.value>=0 else None
        return (get('CashAndCashEquivalents'),get('Borrowings'))
    return (None,None)


def _annual(facts,filing,taxonomy,ccy)->FlowPeriod|None:
    if (filing.form.startswith('20-F'))!=(taxonomy==IFRS): return None
    def pick(tag):
        return _only(x for x in _unique_facts(facts,filing,taxonomy,tag,ccy) if x.end==filing.period and x.start is not None
                     and 350<=(_day(x.end)-_day(x.start)).days+1<=380)
    cfo=next((x for t in MAPPINGS[taxonomy]['cfo'] if (x:=pick(t))),None)
    capex=next((x for t in MAPPINGS[taxonomy]['capex'] if (x:=pick(t)) and cfo and x.start==cfo.start and x.value>=0),None)
    if cfo is None or capex is None: return None
    return FlowPeriod('FY',cfo.start,filing.period,ccy,cfo.value,capex.value,(cfo,),(capex,))


def _same_ytd(refs,filing,latest_fy,compare_end=None):
    """Explicit starts and durations, not calendar labels or single-quarter annualization."""
    start=(_day(latest_fy.end)+timedelta(days=1)).isoformat()
    now=_only(x for x in refs if x.end==filing.period and x.start==start)
    if not now: return None
    days=(_day(now.end)-_day(now.start)).days+1
    if not any(low<=days<=high for low,high in ((77,105),(161,199),(245,290))): return None
    prev=_only(x for x in refs if x.start==latest_fy.start and x.end<latest_fy.end
                 and (compare_end is None or x.end==compare_end)
                 and abs((_day(x.end)-_day(x.start)).days+1-days)<=7)
    return (now,prev) if prev else None


def derive_ttm(facts, latest_fy:FlowPeriod, filing:Filing)->FlowPeriod|None:
    if filing.form not in QUARTER or filing.period<=latest_fy.end: return None
    a,b=latest_fy.cfo_refs[0],latest_fy.capex_refs[0]
    cfo=_same_ytd(_unique_facts(facts,filing,a.taxonomy,a.tag,a.unit),filing,latest_fy)
    if not cfo: return None
    capex=_same_ytd(_unique_facts(facts,filing,b.taxonomy,b.tag,b.unit),filing,latest_fy,compare_end=cfo[1].end)
    if not capex or any(x.value<0 for x in capex): return None
    cfo_v=latest_fy.cfo+cfo[0].value-cfo[1].value
    capex_v=latest_fy.capex+capex[0].value-capex[1].value
    start=_day(cfo[1].end)+timedelta(days=1)
    if not (350<=(_day(filing.period)-start).days+1<=380 and isfinite(cfo_v) and isfinite(capex_v) and capex_v>=0): return None
    return FlowPeriod('TTM',start.isoformat(),filing.period,latest_fy.currency,cfo_v,capex_v,(a,*cfo),(b,*capex))


def select_dcf_period(companyfacts:dict, submissions:dict, ticker:str, *, as_of:date)->DcfPeriod:
    if int(companyfacts['cik']) != int(submissions['cik']) or ticker.upper() not in {v.upper() for v in submissions.get('tickers',())}:
        raise ValueError('CIK o ticker no coincide en EDGAR.')
    facts=companyfacts.get('facts',{})
    filings=[f for f in _recent(submissions,forms=ANNUAL|QUARTER) if f.period<=as_of.isoformat() and f.filed<=as_of.isoformat()]
    annual=closing=None
    for f in (x for x in filings if x.form in ANNUAL):
        possibilities=[v for tax in MAPPINGS for ccy in (('USD',) if tax==US else CURRENCIES) if (v:=_annual(facts,f,tax,ccy))]
        # CompanyFacts can expose reporting currencies and conversions. If multiple
        # pairs coexist, do not silently choose which currency is primary.
        if len(possibilities)==1:
            annual,closing=possibilities[0],f;break
    if annual is None:
        return DcfPeriod(as_of,None,None,None,None,None,None,'FY_UNAVAILABLE')
    tax=annual.cfo_refs[0].taxonomy
    quarterlies=[f for f in filings if f.period>annual.end and f.form in QUARTER]
    if quarterlies:
        newest_close=quarterlies[0].period
        saw_ttm=False
        for quarterly in (q for q in quarterlies if q.period==newest_close):
            cash,debt=_bal(facts,quarterly,tax,annual.currency)
            ttm=derive_ttm(facts,annual,quarterly)
            saw_ttm |= ttm is not None
            if ttm and cash is not None and debt is not None:
                return DcfPeriod(as_of,annual,ttm,ttm,quarterly,cash,debt,'TTM_ALIGNED')
        code='TTM_BALANCE_UNAVAILABLE' if saw_ttm else 'TTM_COMPARABLE_UNAVAILABLE'
    else:
        code='FY_ALIGNED'
    cash,debt=_bal(facts,closing,tax,annual.currency)
    return DcfPeriod(as_of,annual,None,annual,closing,cash,debt,code)


def historical_cagr(rows)->float|None:
    """Rows are (start, end, operating/capex tags, currency, historical CFO−CapEx)."""
    rows=list(rows)
    if len(rows)<2 or len({(tags,ccy) for _,_,tags,ccy,_ in rows})!=1: return None
    for i,(start,end,_tags,_ccy,val) in enumerate(rows):
        if not _iso(start) or not _iso(end) or not isfinite(val) or val<=0: return None
        if not 350<=(_day(end)-_day(start)).days+1<=380: return None
        if i and _day(start)!=_day(rows[i-1][1])+timedelta(days=1): return None
    return (rows[-1][4]/rows[0][4])**(1/(len(rows)-1))-1
