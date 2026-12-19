"""Traceable WACC inputs. Historical accounting ratios never seed marginal Kd or T."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import isfinite, nan

from dcf_sec_period import DcfPeriod, FactRef, US, _bal
from sec_fundamentals import Annual, Metric


@dataclass(frozen=True)
class AccountingRates:
    interest: Metric | None = None
    tax: Metric | None = None
    pretax: Metric | None = None
    opening_debt: FactRef | None = None
    closing_debt: FactRef | None = None

    @property
    def observed_tax(self) -> float | None:
        if self.tax is None or self.pretax is None or self.pretax.value <= 0:
            return None
        return self.tax.value / self.pretax.value

    @property
    def accounting_kd(self) -> float | None:
        if self.interest is None or self.opening_debt is None or self.closing_debt is None:
            return None
        if self.opening_debt.tag != self.closing_debt.tag or min(self.opening_debt.value, self.closing_debt.value) < 0:
            return None
        avg_debt = self.opening_debt.value / 2 + self.closing_debt.value / 2
        return self.interest.value / avg_debt if avg_debt > 0 else None


def accounting_rates(period: DcfPeriod, annual: tuple[Annual, ...], facts: dict) -> AccountingRates:
    fy = period.latest_annual
    if fy is None or fy.currency != 'USD' or fy.cfo_refs[0].taxonomy != US:
        return AccountingRates()
    filing = fy.cfo_refs[0].filing
    yr = next((a for a in annual if a.operating_cash and a.operating_cash.filing == filing), None)
    if yr is None:
        return AccountingRates()

    def same_fy(m):
        return m is not None and m.start == fy.start and m.end == fy.end and m.filing == filing

    interest = yr.interest if same_fy(yr.interest) and yr.interest.value >= 0 else None
    tax, pretax = (yr.tax, yr.pretax) if same_fy(yr.tax) and same_fy(yr.pretax) else (None, None)
    beginning = (date.fromisoformat(fy.start) - timedelta(days=1)).isoformat()
    previous = next((a.operating_cash.filing for a in annual if a.period == beginning and a.operating_cash), None)
    _, ending_debt = _bal(facts, filing, US, fy.currency)
    _, beginning_debt = _bal(facts, previous, US, fy.currency) if previous else (None, None)
    return AccountingRates(interest, tax, pretax, beginning_debt, ending_debt)


@dataclass(frozen=True)
class WaccInputs:
    equity: float = nan
    debt: float = nan
    kd: float = nan
    usable_tax_rate: float = 0.0
    issue: str | None = None


def resolve_wacc_inputs(*, reporting_currency: str | None, cut: date,
                        equity: float | None, equity_date: date | None,
                        debt: float | None, debt_date: date | None, debt_is_market: bool = False,
                        kd: float | None, kd_kind: str, kd_date: date | None = None, kd_source: str = '',
                        tax_enabled: bool = False, marginal_tax: float | None = None,
                        usable_interest_share: float | None = None, tax_basis: str = '') -> WaccInputs:
    if reporting_currency != 'USD':
        return WaccInputs(issue='Moneda del mercado y de las cuentas no verificada en USD.')
    if equity is None or not isfinite(equity) or equity <= 0 or not equity_date or equity_date > cut:
        return WaccInputs(issue='Falta capitalización positiva y fechada en USD.')
    if debt is None or not isfinite(debt) or debt < 0 or not debt_date or debt_date > cut:
        return WaccInputs(issue='Elige deuda de mercado fechada o acepta la deuda contable SEC como aproximación.')
    if debt_is_market and equity_date != debt_date:
        return WaccInputs(issue='Para usar deuda a valor de mercado, E y D deben tener la misma fecha.')
    if equity_date < debt_date:
        return WaccInputs(issue='La fecha de capitalización es anterior al cierre o la fecha de deuda; actualízala.')
    if debt == 0:
        return WaccInputs(equity=equity, debt=0.0)
    if kd_kind not in {'manual','marginal'} or kd is None or not isfinite(kd) or kd < 0:
        return WaccInputs(issue='Falta Kd marginal aportado o un supuesto manual explícito. El coste contable no se usa para descontar.')
    if kd_kind == 'marginal' and (not kd_date or kd_date > cut or not kd_source.strip()):
        return WaccInputs(issue='Completa fecha y fuente del Kd marginal aportado.')
    usable = 0.0
    if tax_enabled:
        if (marginal_tax is None or not isfinite(marginal_tax) or not 0 <= marginal_tax <= 1
                or usable_interest_share is None or not isfinite(usable_interest_share) or not 0 < usable_interest_share <= 1
                or not tax_basis.strip()):
            return WaccInputs(issue='Para aplicar el escudo, documenta el tipo marginal y la parte utilizable de los intereses.')
        usable = marginal_tax * usable_interest_share
    return WaccInputs(equity, debt, kd, usable)


def calculate_wacc(ke: float, kd: float, tax_rate: float, equity_value: float, total_debt: float) -> tuple[float, float, float, float]:
    if (not all(isfinite(x) for x in (ke, equity_value, total_debt)) or equity_value <= 0
            or total_debt < 0 or not isfinite(equity_value + total_debt)):
        return nan, nan, nan, nan
    if total_debt == 0:
        return ke, 1.0, 0.0, nan
    if not isfinite(kd) or kd < 0 or not isfinite(tax_rate) or not 0 <= tax_rate <= 1:
        return nan, nan, nan, nan
    w_e = equity_value / (equity_value + total_debt)
    w_d = total_debt / (equity_value + total_debt)
    after_tax_kd = kd * (1 - tax_rate)
    return w_e * ke + w_d * after_tax_kd, w_e, w_d, after_tax_kd
