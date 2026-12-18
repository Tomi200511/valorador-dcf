"""Pure DCF equity and share-basis contracts. No provider or UI calls."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from math import fsum, isfinite

class Claim(StrEnum):
    EXCESS_CASH='excess_cash'
    NONOPERATING_ASSETS='nonoperating_assets'
    DEBT='financial_debt'
    LEASES='lease_liabilities'
    PREFERREDS='preferred_equity'
    MINORITY='minority_interests'
    PENSIONS='unfunded_pensions'
    OTHER_CLAIMS='other_claims'

class NumberStatus(StrEnum):
    PUBLICADO='observed'
    DERIVADO='calculated'
    MANUAL='assumption'
    NA='not_applicable'
    MISSING='missing'

class LeasePolicy(StrEnum):
    UNVERIFIED='unverified'
    OPERATING='payments_in_operating_flow'
    FINANCING='payments_financing_liability_in_bridge'

class ShareQuality(StrEnum):
    DILUIDAS='diluted_point_in_time'
    BASICAS='basic_point_in_time_provisional'
    RSU_SCENARIO='basic_plus_reported_rsu_gross_provisional'
    MANUAL='manual_point_in_time_assumption'
    MISSING='missing'

@dataclass(frozen=True)
class ShareObservation:
    value: float
    as_at: date
    available: date
    share_class: str
    source: str

@dataclass(frozen=True)
class PotentialDilution:
    id: str
    incremental: float | None
    as_at: date
    available: date
    share_class: str
    source: str
    from_convertible: bool=False
    included_in_debt: bool=False

@dataclass(frozen=True)
class ShareBasis:
    count: float | None
    basis: ShareQuality
    on: date | None
    source: tuple[str,...]=()
    error: str | None=None

@dataclass(frozen=True)
class BridgeItem:
    claim: Claim
    amount: float | None
    currency: str
    as_at: date
    available: date
    state: NumberStatus
    source: str
    materiality_reason: str | None=None

@dataclass(frozen=True)
class BridgeResult:
    equity_common: float | None
    adjusted_from_ev: float | None
    status: str
    items: tuple[BridgeItem,...]=()
    missing: tuple[str,...]=()

_POS={Claim.EXCESS_CASH,Claim.NONOPERATING_ASSETS}

def _valid_num(x,zero_ok):
    try:
        return (type(x) in (int,float) and isfinite(x) and (x>=0 if zero_ok else x>0))
    except OverflowError:
        return False


def options_incremental(units:float, strike:float, reference_price:float)->float|None:
    """Treasury stock for a plain option; policy for other instruments is explicit."""
    if not (_valid_num(units,True) and _valid_num(strike,True) and _valid_num(reference_price,False)): return None
    return units*max(0.,1-strike/reference_price)


def select_dilution(basics, instruments, *, as_of:date, share_class:str, evidence_complete:bool=False,
                    manual:ShareObservation|None=None, allow_basic_provisional:bool=False)->ShareBasis:
    """Do not treat EPS weighted average as an input. Missing instruments are not zero."""
    def fit(s):
        return (s.share_class==share_class and s.as_at<=s.available<=as_of and bool(s.source))
    if manual is not None:
        if not fit(manual) or not _valid_num(manual.value,False):
            return ShareBasis(None,ShareQuality.MISSING,None,error='MANUAL_INVALID')
        return ShareBasis(float(manual.value),ShareQuality.MANUAL,manual.as_at,(manual.source,))
    eligible=sorted((b for b in basics if fit(b) and _valid_num(b.value,False)),key=lambda b:(b.as_at,b.available),reverse=True)
    if not eligible: return ShareBasis(None,ShareQuality.MISSING,None,error='BASIC_UNVERIFIED')
    base=eligible[0]
    if any(x.as_at==base.as_at and x.available==base.available and x.value!=base.value for x in eligible[1:]):
        return ShareBasis(None,ShareQuality.MISSING,None,error='BASIC_AMBIGUOUS')
    details=list(instruments)
    if len({x.id for x in details})!=len(details): return ShareBasis(None,ShareQuality.MISSING,base.as_at,error='DUPLICATE_INSTRUMENT')
    if any(x.from_convertible and x.included_in_debt and x.incremental and x.incremental>0 for x in details):
        return ShareBasis(None,ShareQuality.MISSING,base.as_at,error='CONVERTIBLE_DOUBLE_COUNT')
    if evidence_complete and all(fit(x) and x.as_at==base.as_at and _valid_num(x.incremental,True) for x in details):
        try: total=fsum((base.value,*(x.incremental for x in details)))
        except OverflowError: return ShareBasis(None,ShareQuality.MISSING,base.as_at,error='DILUTION_OVERFLOW')
        if _valid_num(total,False): return ShareBasis(total,ShareQuality.DILUIDAS,base.as_at,(base.source,*(x.source for x in details)))
    if allow_basic_provisional and not evidence_complete:
        return ShareBasis(float(base.value),ShareQuality.BASICAS,base.as_at,(base.source,),error='DILUTION_UNVERIFIED')
    return ShareBasis(None,ShareQuality.MISSING,base.as_at,(base.source,),error='DILUTION_UNVERIFIED')


def reconcile_equity(ev:float, items, *, currency:str, balance_date:date, as_of:date,
                     lease_policy:LeasePolicy, financing_lease_already_in_debt:bool=False)->BridgeResult:
    """The caller proves the cash-flow lease policy. Called only for FCFF, never FCFE."""
    vals=tuple(items); by_claim={i.claim:i for i in vals}
    if (len(vals)!=len(by_claim) or currency=='' or not isinstance(lease_policy,LeasePolicy) or balance_date>as_of):
        return BridgeResult(None,None,'INVALID',vals)
    if type(ev) not in (int,float) or not isfinite(ev): return BridgeResult(None,None,'INVALID',vals)
    if lease_policy==LeasePolicy.UNVERIFIED:
        return BridgeResult(None,None,'INCOMPLETE',vals,tuple(c.value for c in Claim))
    if lease_policy==LeasePolicy.OPERATING and financing_lease_already_in_debt:
        return BridgeResult(None,None,'DOUBLE_COUNT_LEASE',vals)
    lease_excluded=(lease_policy==LeasePolicy.OPERATING or financing_lease_already_in_debt)
    if lease_excluded and (lease:=by_claim.get(Claim.LEASES)) and lease.amount and lease.amount>0:
        return BridgeResult(None,None,'DOUBLE_COUNT_LEASE',vals)
    missing=[]; movements=[]
    for claim in Claim:
        if claim==Claim.LEASES and lease_excluded: continue
        i=by_claim.get(claim)
        # Explicitly evidenced non-applicability is distinct from missing and from zero.
        exists=i and i.as_at==balance_date and balance_date<=i.available<=as_of and i.currency==currency and i.source
        if exists and i.state==NumberStatus.NA and i.materiality_reason and i.amount is None:
            continue
        if not exists or i.state not in (NumberStatus.PUBLICADO,NumberStatus.DERIVADO,NumberStatus.MANUAL) or not _valid_num(i.amount,True):
            missing.append(claim.value); continue
        movements.append(i.amount if claim in _POS else -i.amount)
    if missing: return BridgeResult(None,None,'INCOMPLETE',vals,tuple(missing))
    try:
        adjustments=fsum(movements); total=fsum((ev,adjustments))
    except (ValueError,OverflowError):
        return BridgeResult(None,None,'INVALID',vals)
    return BridgeResult(total,adjustments,'VALID',vals)

@dataclass(frozen=True)
class BridgeContext:
    items: tuple[BridgeItem,...]
    currency: str
    balance_date: date
    as_of: date
    lease_policy: LeasePolicy
    financing_lease_already_in_debt: bool=False

    def apply(self, ev:float)->BridgeResult:
        return reconcile_equity(ev,self.items,currency=self.currency,balance_date=self.balance_date,as_of=self.as_of,
                                lease_policy=self.lease_policy,financing_lease_already_in_debt=self.financing_lease_already_in_debt)
