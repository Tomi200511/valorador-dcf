"""Company Facts to dated DCF inputs. Market quotes are deliberately separate."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Any

# Scope to U.S. registrants with consolidated USD/US-GAAP statements.
# Form 20-F/IFRS, banks, foreign local listings and nonidentical share classes
# require a separate, validated mapping; a failure here must not become zero.
_ALLOWED_FORMS = {'10-K','10-K/A','10-Q','10-Q/A'}

@dataclass(frozen=True)
class Filing:
    accession: str
    form: str
    period: str
    filed: str
    url: str

@dataclass(frozen=True)
class Metric:
    value: float
    basis: str
    start: str | None
    filing: Filing
    end: str | None = None

@dataclass(frozen=True)
class Annual:
    period: str
    operating_cash: Metric | None
    capex: Metric | None
    interest: Metric | None
    tax: Metric | None
    pretax: Metric | None
    diluted: Metric | None

@dataclass(frozen=True)
class Company:
    cik: int
    name: str
    industry: str
    currency: str
    market_shares: Metric | None
    cash: Metric | None
    debt: Metric | None
    annual: tuple[Annual, ...]
    warnings: tuple[str, ...]


def _iso(value: Any) -> str | None:
    if not isinstance(value,str): return None
    try:
        return value if date.fromisoformat(value).isoformat()==value else None
    except ValueError:
        return None


def _recent(submissions: dict, *, forms: set[str] | None = None) -> list[Filing]:
    import re
    cik = int(submissions['cik'])
    recent = submissions.get('filings',{}).get('recent',{})
    rows=[]
    forms = _ALLOWED_FORMS if forms is None else forms
    cols=('accessionNumber','form','reportDate','filingDate','primaryDocument')
    for a,f,e,fd,doc in zip(*(recent.get(k,[]) for k in cols),strict=True):
        if (f not in forms or not _iso(e) or not _iso(fd) or e>fd or
            not re.fullmatch(r'\d{10}-\d{2}-\d{6}',a) or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.html?',doc) or '..' in doc):
            continue
        url=f'https://www.sec.gov/Archives/edgar/data/{cik}/{a.replace("-","")}/{doc}'
        rows.append(Filing(a,f,e,fd,url))
    return sorted(rows,key=lambda x:(x.period,x.filed),reverse=True)


def _points(facts: dict, tag: str, unit: str, filing: Filing, *, taxonomy: str='us-gaap',
            is_duration: bool=False, cover: bool=False) -> list[tuple[float,str|None,str]]:
    options=facts.get(taxonomy,{}).get(tag,{}).get('units',{}).get(unit,[])
    found=set()
    for x in options:
        if x.get('accn')!=filing.accession or (x.get('filed') is not None and x.get('filed')!=filing.filed):
            continue
        end,start=x.get('end'),x.get('start')
        if not _iso(end): continue
        if cover:
            if not filing.period <= end <= filing.filed: continue
        elif end!=filing.period:
            continue
        v=x.get('val')
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v): continue
        if is_duration:
            if not _iso(start) or not 330 <= (date.fromisoformat(end)-date.fromisoformat(start)).days <= 400: continue
        elif start is not None:
            continue
        found.add((float(v),start,end))
    return sorted(found,key=lambda z:(z[2],z[1] or '',z[0]),reverse=True)


def _one(facts:dict,tags:tuple[str,...],filing:Filing,*,unit='USD',is_duration=False,start=None,taxonomy='us-gaap',cover=False) -> Metric|None:
    for tag in tags:
        values=_points(facts,tag,unit,filing,taxonomy=taxonomy,is_duration=is_duration,cover=cover)
        if start is not None: values=[v for v in values if v[1]==start]
        if values and cover: values=[v for v in values if v[2]==values[0][2]]
        if len(values)==1: return Metric(values[0][0],tag,values[0][1],filing,values[0][2])
    return None


def _combine(metrics:tuple[Metric,...], filing:Filing, fact:str) -> Metric:
    return Metric(sum(m.value for m in metrics),fact,None,filing,filing.period)


def _balance(facts:dict,balance:Filing) -> tuple[Metric | None,Metric | None]:
    """Existing provisional cash/debt calculation, for one explicit reporting period."""
    # Use cash+ST investments only if as-filed or separately classified current.
    cash=_one(facts,('CashCashEquivalentsAndShortTermInvestments',),balance)
    if cash is None:
        cash=_one(facts,('CashAndCashEquivalentsAtCarryingValue',),balance)
        st=_one(facts,('ShortTermInvestments','MarketableSecuritiesCurrent','DebtSecuritiesCurrent'),balance)
        if cash and st and min(cash.value,st.value)>=0:
            cash=_combine((cash,st),balance,f'{cash.basis} + {st.basis}')
    # Never add a short-term catch-all to its own subsets. Long-term debt total
    # already includes the current part (where separately reported).
    debt=_one(facts,('DebtAndCapitalLeaseObligations','LongTermDebtAndFinanceLeaseObligations','LongTermDebt'),balance)
    current=_one(facts,('LongTermDebtCurrent',),balance)
    long=_one(facts,('LongTermDebtNoncurrent',),balance)
    short=_one(facts,('ShortTermBorrowings','ShortTermDebtCurrent','CommercialPaper'),balance)
    aggregate_current=_one(facts,('DebtCurrent',),balance)
    if aggregate_current and current and long and aggregate_current.value >= current.value:
        debt=_combine((long,aggregate_current),balance,f'{long.basis} + {aggregate_current.basis}')
    elif debt is None and long and current:
        debt=_combine((long,current),balance,f'{long.basis} + {current.basis}')
        if short: debt=_combine((debt,short),balance,f'{debt.basis} + {short.basis}')
    elif debt and debt.basis=='LongTermDebt' and short:
        debt=_combine((debt,short),balance,f'{debt.basis} + {short.basis}')
    return cash,debt


def extract(sec_facts:dict,submissions:dict,ticker:str,*,as_of:date|None=None) -> Company:
    cik=int(submissions['cik'])
    if (int(sec_facts['cik'])!=cik or ticker.upper() not in {s.upper() for s in submissions.get('tickers',[])}):
        raise ValueError('CIK o ticker no coincide en EDGAR.')
    if str(submissions.get('sic',''))[:2] in {'60','61','62','63','64','65','67'}:
        raise ValueError('El DCF empresarial no cubre este sector financiero o inmobiliario con el mapeo actual.')
    facts=sec_facts.get('facts',{})
    filings=[f for f in _recent(submissions) if as_of is None or f.filed<=as_of.isoformat()]
    if not facts.get('us-gaap') or not filings:
        raise ValueError('No hay cuentas consolidadas US-GAAP compatibles en SEC para este emisor.')
    by_period={}
    for item in filings:
        if item.form not in {'10-K','10-K/A'}:continue
        ocf=_one(facts,('NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'),item,is_duration=True)
        capex=_one(facts,('PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets'),item,is_duration=True,start=ocf.start if ocf else None)
        interest=_one(facts,('InterestExpenseDebt','InterestExpense','InterestAndDebtExpense'),item,is_duration=True,start=ocf.start if ocf else None)
        pretax=_one(facts,('IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest','IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'),item,is_duration=True,start=ocf.start if ocf else None)
        tax=_one(facts,('IncomeTaxExpenseBenefit',),item,is_duration=True,start=pretax.start if pretax else None)
        diluted=_one(facts,('WeightedAverageNumberOfDilutedSharesOutstanding',),item,unit='shares',is_duration=True,start=ocf.start if ocf else None)
        # Amendments may not reproduce the accounts. An incomplete later amendment
        # does not displace an earlier complete statement for the same fiscal close.
        a=Annual(item.period,ocf,capex,interest,tax,pretax,diluted)
        if item.period not in by_period or (ocf and capex and not (by_period[item.period].operating_cash and by_period[item.period].capex)):
            by_period[item.period]=a
    annual=tuple(sorted(by_period.values(),key=lambda a:a.period)[-5:])
    warnings=[]
    balance=filings[0]
    cash,debt=_balance(facts,balance)
    if not cash: warnings.append('N/D: la SEC no devolvió caja consolidada compatible para el último cierre.')
    if not debt: warnings.append('N/D: la SEC no devolvió deuda consolidada compatible para el último cierre.')
    market_shares=_one(facts,('EntityCommonStockSharesOutstanding',),balance,unit='shares',taxonomy='dei',cover=True)
    if market_shares is None:
        market_shares=_one(facts,('CommonStockSharesOutstanding',),balance,unit='shares')
    if len(submissions.get('tickers',[]))!=1:
        market_shares=None
        warnings.append('No se estima capitalización con una sola clase: el emisor tiene varios símbolos asociados.')
    return Company(cik,submissions.get('name') or sec_facts.get('entityName') or ticker,
                   submissions.get('sicDescription') or 'N/D','USD',market_shares,cash,debt,annual,tuple(warnings))
