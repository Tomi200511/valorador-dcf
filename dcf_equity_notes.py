"""Audited point-in-time instrument examples. Not a general XBRL inference or estimate."""
from dataclasses import dataclass
from datetime import date

@dataclass(frozen=True)
class ReviewedNote:
    issuer:str
    accession:str
    close:date
    filed:date
    currency:str
    ordinary_shares:int
    other_economic_classes:bool
    rsu:int | None
    reported_potential:int | None
    operating_lease:float|None
    finance_lease:float
    recorded_debt:float
    lease_scope:str
    source_shares:str
    source_leases:str
    source_debt:str

    @property
    def disclosed_rsu_scenario(self):
        # Gross vesting of disclosed RSUs. Does not assert no other dilution,
        # or that award conditions/tax withholding have no effect in reality.
        if self.other_economic_classes or self.rsu is None:return None
        return self.ordinary_shares+self.rsu

APPLE='https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/'
FERRARI='https://www.sec.gov/Archives/edgar/data/1648416/000164841626000024/'
APPLE_FY26=ReviewedNote('AAPL','0000320193-26-000026',date(2026,9,26),date(2026,11,3),'USD',14_532_259_000,False,142_405_000,
                        None,12_912_000_000,1_456_000_000,80_111_000_000,'other_liabilities_not_in_term_debt',APPLE+'R20.htm',APPLE+'R17.htm',APPLE+'aapl-20260926.htm')
FERRARI_FY25=ReviewedNote('RACE','0001648416-26-000024',date(2025,12,31),date(2026,2,19),'EUR',177_278_893,True,44_978,
                          195_419,None,162_147_000,2_884_220_000,'included_in_total_debt',FERRARI+'R130.htm',FERRARI+'R31.htm',FERRARI+'race-20251231.htm')


def verified_note(ticker:str,accession:str,close:date,as_of:date,currency:str):
    """Nothing carries from one period, currency, issuer or class to another."""
    return next((n for n in (APPLE_FY26,FERRARI_FY25) if (n.issuer,n.accession,n.close,n.currency)==(ticker,accession,close,currency)
                 and n.close<=n.filed<=as_of),None)
