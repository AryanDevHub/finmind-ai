"""calculator.py — Pure Decimal deterministic Indian individual income tax calculator.

Implements:
  - Income aggregation (salary + basic interest/misc)
  - Standard deduction & statutory HRA Sec 10(13A) 3-limb minimum (Old Regime)
  - Chapter VI-A caps (80C, 80D self + parents, 80CCD(1B), 80TTA/80TTB, conditional 80CCD(2))
  - Slab-by-slab trace
  - Sec 87A rebate + New Regime marginal relief
  - Surcharge slabs + New Regime 25% cap + surcharge marginal relief
  - 4% Health & Education Cess
  - Sec 288A (taxable income) & Sec 288B (final tax payable/refundable) ₹10 rounding
  - TDS/advance/self-assessment tax credits
  - Zero float arithmetic anywhere in money calculation paths.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from backend.financial.tax.models import (
    DeductionAppliedItem,
    RulePackage,
    SlabLineItem,
    SurchargeSlab,
    TaxCalculationBreakdown,
    TaxProfileInput,
    TaxRegime,
    TaxSlab,
)
from backend.financial.tax.registry import get_rule_package

_ZERO = Decimal("0")
_ONE = Decimal("1")
_HUNDRED = Decimal("100")
_TEN = Decimal("10")


def round_rupee_half_up(value: Decimal) -> Decimal:
    return value.quantize(_ONE, rounding=ROUND_HALF_UP)


def round_288a_288b(value: Decimal) -> Decimal:
    """Statutory Indian Income-tax Act Sec 288A / 288B rounding to nearest multiple of ₹10.

    Drops paise first; if last digit is >= 5 rounds up to next ₹10, else down to previous ₹10.
    Works symmetrically on negative (refund) amounts using magnitude.
    """
    sign = Decimal("-1") if value < _ZERO else _ONE
    whole = abs(value).to_integral_value(rounding=ROUND_DOWN)
    rem = whole % _TEN
    if rem >= Decimal("5"):
        rounded = whole + (_TEN - rem)
    else:
        rounded = whole - rem
    return sign * rounded


def _calc_slabs(taxable: Decimal, slabs: tuple[TaxSlab, ...]) -> tuple[Decimal, list[SlabLineItem]]:
    total = _ZERO
    prev = _ZERO
    lines: list[SlabLineItem] = []
    for slab in slabs:
        if taxable <= prev:
            lines.append(SlabLineItem(label=slab.label, rate_pct=slab.rate * _HUNDRED, taxable_in_slab=_ZERO, tax_amount=_ZERO))
            continue
        upper = taxable if slab.upper_limit is None else min(taxable, slab.upper_limit)
        slice_amt = max(_ZERO, upper - prev)
        tax_amt = (slice_amt * slab.rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total += tax_amt
        lines.append(
            SlabLineItem(
                label=slab.label,
                rate_pct=(slab.rate * _HUNDRED).quantize(Decimal("0.01")),
                taxable_in_slab=slice_amt,
                tax_amount=tax_amt,
            )
        )
        if slab.upper_limit is not None:
            prev = slab.upper_limit
    return round_rupee_half_up(total), lines


def _pick_surcharge_rate(taxable: Decimal, slabs: tuple[SurchargeSlab, ...], cap: Decimal | None = None) -> tuple[Decimal, Decimal | None]:
    rate = _ZERO
    crossed_threshold: Decimal | None = None
    for s in slabs:
        if taxable > s.threshold:
            rate = s.rate
            crossed_threshold = s.threshold
    if cap is not None and rate > cap:
        rate = cap
    return rate, crossed_threshold


def _calc_surcharge_with_marginal_relief(
    taxable: Decimal,
    tax_after_rebate: Decimal,
    slabs: tuple[TaxSlab, ...],
    surcharge_slabs: tuple[SurchargeSlab, ...],
    surcharge_cap: Decimal | None = None,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Return (rate_pct, surcharge_raw, marginal_relief, surcharge_final)."""
    if tax_after_rebate <= _ZERO:
        return _ZERO, _ZERO, _ZERO, _ZERO
    rate, threshold = _pick_surcharge_rate(taxable, surcharge_slabs, surcharge_cap)
    if rate <= _ZERO or threshold is None:
        return _ZERO, _ZERO, _ZERO, _ZERO

    surcharge_raw = round_rupee_half_up(tax_after_rebate * rate)
    total_with_surcharge = tax_after_rebate + surcharge_raw

    # Compute tax + surcharge at the threshold itself for marginal relief check
    tax_at_threshold, _ = _calc_slabs(threshold, slabs)
    prev_rate, _ = _pick_surcharge_rate(threshold, surcharge_slabs, surcharge_cap)
    surcharge_at_threshold = round_rupee_half_up(tax_at_threshold * prev_rate)
    total_at_threshold = tax_at_threshold + surcharge_at_threshold

    max_allowed = total_at_threshold + (taxable - threshold)
    if total_with_surcharge > max_allowed:
        relief = round_rupee_half_up(total_with_surcharge - max_allowed)
        surcharge_final = max(_ZERO, surcharge_raw - relief)
        return (rate * _HUNDRED).quantize(Decimal("0.01")), surcharge_raw, relief, surcharge_final
    return (rate * _HUNDRED).quantize(Decimal("0.01")), surcharge_raw, _ZERO, surcharge_raw


def compute_hra_exemption(
    *,
    basic_salary: Decimal | None,
    hra_received: Decimal | None,
    annual_rent_paid: Decimal | None,
    is_metro_city: bool | None,
) -> tuple[Decimal, str | None]:
    """Statutory Sec 10(13A) / Rule 2A 3-limb minimum. Returns (0, warning) if inputs incomplete."""
    if annual_rent_paid is None or annual_rent_paid <= _ZERO:
        return _ZERO, None
    missing = []
    if basic_salary is None:
        missing.append("basic_salary")
    if hra_received is None:
        missing.append("hra_received")
    if is_metro_city is None:
        missing.append("is_metro_city")
    if missing:
        return _ZERO, f"HRA Sec 10(13A) not computed (missing: {', '.join(missing)}); no estimate substituted."
    assert basic_salary is not None and hra_received is not None and is_metro_city is not None
    limb_1 = hra_received
    limb_2 = (basic_salary * (Decimal("0.50") if is_metro_city else Decimal("0.40")))
    limb_3 = max(_ZERO, annual_rent_paid - (basic_salary * Decimal("0.10")))
    exempt = round_rupee_half_up(min(limb_1, limb_2, limb_3))
    return max(_ZERO, exempt), None


def _calc_id(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return "calc_" + hashlib.sha256(canonical).hexdigest()[:16]


def calculate_tax(
    profile: TaxProfileInput,
    regime: TaxRegime,
    *,
    rule_package: RulePackage | None = None,
    allow_requires_review: bool = False,
) -> TaxCalculationBreakdown:
    """Calculate deterministic Indian income tax for one regime without mutating `profile`."""
    pkg = rule_package or get_rule_package(profile.financial_year, allow_requires_review=allow_requires_review)
    now = datetime.now(timezone.utc)
    assumptions: list[str] = []
    warnings: list[str] = []
    missing: list[str] = []
    unsupported: list[str] = []

    if pkg.status == "requires_review":
        warnings.append(
            f"Rule package {pkg.rule_id} ({pkg.rule_version}) is status='requires_review' — "
            "Gazette section mapping and CA review remain pending."
        )
    if not pkg.professional_ca_review_completed:
        warnings.append("Decision-support calculation only; qualified Chartered Accountant sign-off not completed.")

    # Unsupported residency / income gates (never silently estimate!)
    if profile.residency_status != "resident":
        unsupported.append(
            f"Residency status '{profile.residency_status}' is outside Phase 3 resident-individual scope."
        )
    if profile.has_capital_gains:
        unsupported.append("Capital gains (special rates u/s 111A/112/112A) are unsupported in Phase 3.")
    if profile.has_business_income:
        unsupported.append("Business / profession income (PGBP) is unsupported in Phase 3.")
    if profile.has_foreign_income:
        unsupported.append("Foreign income / assets (Schedule FA / DTAA) are unsupported in Phase 3.")
    if profile.has_house_property_income_or_loss:
        unsupported.append("House property income/loss (Sec 22-27 / Sec 24(b)) is unsupported in Phase 3.")

    if profile.gross_salary is None:
        missing.append("gross_salary")

    calc_id = _calc_id({"rule": pkg.rule_id, "ver": pkg.rule_version, "regime": regime, "profile": profile.model_dump(mode="json")})
    regime_label = "New Regime (Sec 115BAC)" if regime == "new" else "Old Regime (With Exemptions)"

    if unsupported:
        return TaxCalculationBreakdown(
            calculation_id=calc_id,
            rule_id=pkg.rule_id,
            rule_version=pkg.rule_version,
            rule_status=pkg.status,
            legislation=pkg.legislation,
            financial_year=pkg.financial_year,
            assessment_year=pkg.assessment_year,
            regime=regime,
            regime_label=regime_label,
            residency_status=profile.residency_status,
            age_bracket=profile.age_bracket,
            status="unsupported",
            missing_fields=missing,
            unsupported_reasons=unsupported,
            warnings=warnings,
            source_urls=list(pkg.source_urls),
            computed_at=now,
        )

    if profile.gross_salary is None:
        return TaxCalculationBreakdown(
            calculation_id=calc_id,
            rule_id=pkg.rule_id,
            rule_version=pkg.rule_version,
            rule_status=pkg.status,
            legislation=pkg.legislation,
            financial_year=pkg.financial_year,
            assessment_year=pkg.assessment_year,
            regime=regime,
            regime_label=regime_label,
            residency_status=profile.residency_status,
            age_bracket=profile.age_bracket,
            status="incomplete",
            missing_fields=missing,
            warnings=warnings,
            source_urls=list(pkg.source_urls),
            computed_at=now,
        )

    gross_salary = round_rupee_half_up(profile.gross_salary)
    interest_inc = round_rupee_half_up(profile.other_income_interest or _ZERO)
    misc_inc = round_rupee_half_up(profile.other_income_misc or _ZERO)
    other_income = interest_inc + misc_inc
    gross_total = gross_salary + other_income

    if profile.other_income_interest is None:
        assumptions.append("Savings/FD interest not provided; treated as ₹0 until bank/AIS evidence is confirmed.")
    if profile.tds_paid is None:
        warnings.append("TDS paid is unknown; net payable/refundable balance cannot be determined.")

    deduction_items: list[DeductionAppliedItem] = []
    hra_exempt = _ZERO
    chapter_via = _ZERO

    if regime == "new":
        std_ded = min(pkg.new_standard_deduction, gross_salary) if gross_salary > _ZERO else _ZERO
        slabs = pkg.new_slabs
        rebate_threshold = pkg.new_rebate_threshold
        rebate_max = pkg.new_rebate_max
        rebate_mr = pkg.new_rebate_marginal_relief
        surcharge_slabs = pkg.new_surcharge_slabs
        surcharge_cap = pkg.new_surcharge_cap

        # Conditional Sec 80CCD(2) employer NPS (allowed under New Regime)
        if profile.employer_nps_80ccd2 and profile.employer_nps_80ccd2 > _ZERO:
            if profile.basic_salary is None or profile.employer_sector == "unknown":
                warnings.append("Sec 80CCD(2) excluded: requires confirmed basic_salary and employer_sector.")
            else:
                pct = pkg.employer_nps_80ccd2_pct_govt if profile.employer_sector == "government" else pkg.employer_nps_80ccd2_pct_new_private
                cap_nps2 = round_rupee_half_up(profile.basic_salary * pct)
                allowed_nps2 = min(round_rupee_half_up(profile.employer_nps_80ccd2), cap_nps2)
                chapter_via += allowed_nps2
                deduction_items.append(
                    DeductionAppliedItem(
                        section="Sec 80CCD(2)",
                        claimed=round_rupee_half_up(profile.employer_nps_80ccd2),
                        cap=cap_nps2,
                        allowed=allowed_nps2,
                        note=f"Employer NPS capped at {int(pct * 100)}% of basic salary ({profile.employer_sector}).",
                    )
                )
    else:
        std_ded = min(pkg.old_standard_deduction, gross_salary) if gross_salary > _ZERO else _ZERO
        if profile.age_bracket == "super_senior_80_plus":
            slabs = pkg.old_slabs_super_senior
        elif profile.age_bracket == "senior_60_79":
            slabs = pkg.old_slabs_senior
        else:
            slabs = pkg.old_slabs_below_60
        rebate_threshold = pkg.old_rebate_threshold
        rebate_max = pkg.old_rebate_max
        rebate_mr = pkg.old_rebate_marginal_relief
        surcharge_slabs = pkg.old_surcharge_slabs
        surcharge_cap = None

        # HRA Sec 10(13A)
        hra_exempt, hra_warn = compute_hra_exemption(
            basic_salary=profile.basic_salary,
            hra_received=profile.hra_received,
            annual_rent_paid=profile.annual_rent_paid,
            is_metro_city=profile.is_metro_city,
        )
        if hra_warn:
            warnings.append(hra_warn)

        # 80C
        if profile.deduction_80c and profile.deduction_80c > _ZERO:
            c80 = min(round_rupee_half_up(profile.deduction_80c), pkg.cap_80c)
            chapter_via += c80
            deduction_items.append(
                DeductionAppliedItem(
                    section="Sec 80C",
                    claimed=round_rupee_half_up(profile.deduction_80c),
                    cap=pkg.cap_80c,
                    allowed=c80,
                    note="Capped at ₹1,50,000 under Old Regime.",
                )
            )
            if not profile.confirmed_fields.get("deduction_80c", False):
                warnings.append("Sec 80C amount is unconfirmed — verify supporting proof before relying on this estimate.")

        # 80D (self + parents)
        self_cap = pkg.cap_80d_self_senior if profile.age_bracket != "below_60" else pkg.cap_80d_self_below_60
        if profile.deduction_80d_self and profile.deduction_80d_self > _ZERO:
            a80d_s = min(round_rupee_half_up(profile.deduction_80d_self), self_cap)
            chapter_via += a80d_s
            deduction_items.append(
                DeductionAppliedItem(
                    section="Sec 80D (Self/Family)",
                    claimed=round_rupee_half_up(profile.deduction_80d_self),
                    cap=self_cap,
                    allowed=a80d_s,
                    note=f"Capped at ₹{int(self_cap):,} ({profile.age_bracket}).",
                )
            )
        parent_cap = pkg.cap_80d_parents_senior if profile.parents_are_senior else pkg.cap_80d_parents_below_60
        if profile.deduction_80d_parents and profile.deduction_80d_parents > _ZERO:
            a80d_p = min(round_rupee_half_up(profile.deduction_80d_parents), parent_cap)
            chapter_via += a80d_p
            deduction_items.append(
                DeductionAppliedItem(
                    section="Sec 80D (Parents)",
                    claimed=round_rupee_half_up(profile.deduction_80d_parents),
                    cap=parent_cap,
                    allowed=a80d_p,
                    note=f"Capped at ₹{int(parent_cap):,} ({'senior' if profile.parents_are_senior else 'below 60'}).",
                )
            )

        # 80CCD(1B)
        if profile.nps_80ccd_1b and profile.nps_80ccd_1b > _ZERO:
            anps = min(round_rupee_half_up(profile.nps_80ccd_1b), pkg.cap_80ccd_1b)
            chapter_via += anps
            deduction_items.append(
                DeductionAppliedItem(
                    section="Sec 80CCD(1B)",
                    claimed=round_rupee_half_up(profile.nps_80ccd_1b),
                    cap=pkg.cap_80ccd_1b,
                    allowed=anps,
                    note="Additional NPS Tier-1 voluntary deduction capped at ₹50,000.",
                )
            )

        # 80CCD(2) Old Regime
        if profile.employer_nps_80ccd2 and profile.employer_nps_80ccd2 > _ZERO:
            if profile.basic_salary is None or profile.employer_sector == "unknown":
                warnings.append("Sec 80CCD(2) excluded: requires confirmed basic_salary and employer_sector.")
            else:
                pct = pkg.employer_nps_80ccd2_pct_govt if profile.employer_sector == "government" else pkg.employer_nps_80ccd2_pct_old_private
                cap_nps2 = round_rupee_half_up(profile.basic_salary * pct)
                allowed_nps2 = min(round_rupee_half_up(profile.employer_nps_80ccd2), cap_nps2)
                chapter_via += allowed_nps2
                deduction_items.append(
                    DeductionAppliedItem(
                        section="Sec 80CCD(2)",
                        claimed=round_rupee_half_up(profile.employer_nps_80ccd2),
                        cap=cap_nps2,
                        allowed=allowed_nps2,
                        note=f"Employer NPS capped at {int(pct * 100)}% of basic salary ({profile.employer_sector}).",
                    )
                )

        # 80TTA / 80TTB on interest income (Old Regime only)
        if interest_inc > _ZERO:
            if profile.age_bracket == "below_60":
                att = min(interest_inc, pkg.cap_80tta)
                sec_name = "Sec 80TTA"
                cap_tt = pkg.cap_80tta
                note_tt = "Savings interest deduction (FD interest excluded in practice — confirm breakup)."
            else:
                att = min(interest_inc, pkg.cap_80ttb)
                sec_name = "Sec 80TTB"
                cap_tt = pkg.cap_80ttb
                note_tt = "Senior citizen interest deduction up to ₹50,000."
            chapter_via += att
            deduction_items.append(
                DeductionAppliedItem(section=sec_name, claimed=interest_inc, cap=cap_tt, allowed=att, note=note_tt)
            )

    taxable_raw = max(_ZERO, gross_total - std_ded - hra_exempt - chapter_via)
    taxable_288a = round_288a_288b(taxable_raw)

    slab_tax, slab_lines = _calc_slabs(taxable_288a, slabs)

    # Sec 87A rebate + New Regime marginal relief
    rebate_87a = _ZERO
    rebate_mr_amt = _ZERO
    if taxable_288a <= rebate_threshold:
        rebate_87a = min(slab_tax, rebate_max)
        tax_after_rebate = max(_ZERO, slab_tax - rebate_87a)
    elif rebate_mr:
        excess = taxable_288a - rebate_threshold
        if slab_tax > excess:
            rebate_mr_amt = round_rupee_half_up(slab_tax - excess)
            tax_after_rebate = max(_ZERO, excess)
        else:
            tax_after_rebate = slab_tax
    else:
        tax_after_rebate = slab_tax

    # Surcharge + marginal relief
    surcharge_rate_pct, surcharge_raw, surcharge_mr, surcharge_final = _calc_surcharge_with_marginal_relief(
        taxable_288a, tax_after_rebate, slabs, surcharge_slabs, surcharge_cap
    )

    cess = round_rupee_half_up((tax_after_rebate + surcharge_final) * pkg.cess_rate)
    total_before_round = tax_after_rebate + surcharge_final + cess
    total_tax = round_288a_288b(total_before_round)

    other_credits = round_rupee_half_up((profile.advance_tax_paid or _ZERO) + (profile.self_assessment_tax_paid or _ZERO))
    if profile.tds_paid is not None:
        tds_credit = round_rupee_half_up(profile.tds_paid)
        net_balance = round_288a_288b(total_tax - tds_credit - other_credits)
    else:
        tds_credit = None
        net_balance = None

    eff_rate = (total_tax / gross_total * _HUNDRED).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if gross_total > _ZERO else _ZERO

    out_status = "requires_review" if pkg.status == "requires_review" else "computed"
    return TaxCalculationBreakdown(
        calculation_id=calc_id,
        rule_id=pkg.rule_id,
        rule_version=pkg.rule_version,
        rule_status=pkg.status,
        legislation=pkg.legislation,
        financial_year=pkg.financial_year,
        assessment_year=pkg.assessment_year,
        regime=regime,
        regime_label=regime_label,
        residency_status=profile.residency_status,
        age_bracket=profile.age_bracket,
        status=out_status,
        gross_salary=gross_salary,
        other_income=other_income,
        gross_total_income=gross_total,
        standard_deduction=std_ded,
        hra_exemption=hra_exempt,
        chapter_via_deductions=chapter_via,
        deduction_breakdown=deduction_items,
        taxable_income_raw=taxable_raw,
        taxable_income_rounded_288a=taxable_288a,
        slab_breakdown=slab_lines,
        slab_tax=slab_tax,
        rebate_87a=rebate_87a,
        rebate_marginal_relief=rebate_mr_amt,
        tax_after_rebate=tax_after_rebate,
        surcharge_rate_pct=surcharge_rate_pct,
        surcharge_raw=surcharge_raw,
        surcharge_marginal_relief=surcharge_mr,
        surcharge_final=surcharge_final,
        health_education_cess=cess,
        total_tax_before_rounding=total_before_round,
        total_tax_liability=total_tax,
        tds_credit=tds_credit,
        other_tax_credits=other_credits,
        net_payable_or_refund=net_balance,
        effective_tax_rate_pct=eff_rate,
        assumptions=assumptions,
        missing_fields=missing,
        unsupported_reasons=unsupported,
        warnings=warnings,
        source_urls=list(pkg.source_urls),
        computed_at=now,
    )
