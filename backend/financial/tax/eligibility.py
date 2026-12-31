"""eligibility.py — Deterministic deduction eligibility checker with statutory citations."""
from __future__ import annotations

from decimal import Decimal

from backend.financial.tax.models import DeductionEligibilityItem, RulePackage, TaxProfileInput, TaxRegime
from backend.financial.tax.registry import get_rule_package

_ZERO = Decimal("0")


def evaluate_deduction_eligibility(
    profile: TaxProfileInput,
    *,
    selected_regime: TaxRegime = "old",
    rule_package: RulePackage | None = None,
    allow_requires_review: bool = False,
) -> list[DeductionEligibilityItem]:
    """Classify each supported deduction using explicit 6-state eligibility semantics.

    Never assumes bank transactions or unconfirmed claims automatically qualify.
    """
    pkg = rule_package or get_rule_package(profile.financial_year, allow_requires_review=allow_requires_review)
    items: list[DeductionEligibilityItem] = []

    def _check_old_only(
        section: str,
        title: str,
        claimed: Decimal | None,
        limit: Decimal,
        field_key: str,
        legal_ref: str,
        evidence: list[str],
        rationale_ok: str,
    ) -> DeductionEligibilityItem:
        if selected_regime == "new":
            return DeductionEligibilityItem(
                section=section,
                title=title,
                status="ineligible",
                regime_applicability="old_only",
                claimed_amount=claimed,
                eligible_limit=limit,
                allowed_estimate=_ZERO,
                remaining_headroom=_ZERO,
                legal_reference=legal_ref,
                required_evidence=evidence,
                rationale=f"Not deductible under New Regime (Sec 115BAC). Switch to Old Regime to claim up to ₹{int(limit):,}.",
            )
        if claimed is None:
            return DeductionEligibilityItem(
                section=section,
                title=title,
                status="missing_evidence",
                regime_applicability="old_only",
                claimed_amount=None,
                eligible_limit=limit,
                allowed_estimate=None,
                remaining_headroom=None,
                legal_reference=legal_ref,
                required_evidence=evidence,
                rationale="No amount or supporting document confirmed yet. Missing stays unknown.",
            )
        allowed = min(claimed, limit)
        headroom = max(_ZERO, limit - allowed)
        is_confirmed = profile.confirmed_fields.get(field_key, False)
        return DeductionEligibilityItem(
            section=section,
            title=title,
            status="confirmed_eligible" if is_confirmed else "potentially_eligible",
            regime_applicability="old_only",
            claimed_amount=claimed,
            eligible_limit=limit,
            allowed_estimate=allowed,
            remaining_headroom=headroom,
            legal_reference=legal_ref,
            required_evidence=evidence,
            rationale=rationale_ok if is_confirmed else f"{rationale_ok} (Awaiting human evidence confirmation.)",
        )

    items.append(
        _check_old_only(
            "Sec 80C",
            "EPF / PPF / ELSS / Term Life / Tuition Fees",
            profile.deduction_80c,
            pkg.cap_80c,
            "deduction_80c",
            "Income-tax Act, 1961 — Sec 80C",
            ["EPF/VPF passbook or Form 16 Part B", "ELSS / PPF contribution receipt", "Life insurance premium receipt"],
            "Eligible up to ₹1,50,000 aggregate ceiling under Old Regime.",
        )
    )

    self_cap = pkg.cap_80d_self_senior if profile.age_bracket != "below_60" else pkg.cap_80d_self_below_60
    items.append(
        _check_old_only(
            "Sec 80D (Self & Family)",
            "Health Insurance Premium & Preventive Checkup",
            profile.deduction_80d_self,
            self_cap,
            "deduction_80d_self",
            "Income-tax Act, 1961 — Sec 80D",
            ["Insurer 80D certificate (non-cash payment)", "Policyholder relationship & age proof"],
            f"Eligible up to ₹{int(self_cap):,} for self/spouse/children ({profile.age_bracket}).",
        )
    )

    parent_cap = pkg.cap_80d_parents_senior if profile.parents_are_senior else pkg.cap_80d_parents_below_60
    items.append(
        _check_old_only(
            "Sec 80D (Parents)",
            "Parents Health Insurance Premium",
            profile.deduction_80d_parents,
            parent_cap,
            "deduction_80d_parents",
            "Income-tax Act, 1961 — Sec 80D",
            ["Parents' insurer 80D certificate (non-cash)", "Senior-citizen age proof if ≥60"],
            f"Eligible up to ₹{int(parent_cap):,} for parents ({'senior' if profile.parents_are_senior else 'below 60'}).",
        )
    )

    items.append(
        _check_old_only(
            "Sec 80CCD(1B)",
            "Voluntary NPS Tier-1 Contribution",
            profile.nps_80ccd_1b,
            pkg.cap_80ccd_1b,
            "nps_80ccd_1b",
            "Income-tax Act, 1961 — Sec 80CCD(1B)",
            ["NPS Tier-1 PRAN contribution statement"],
            "Additional ₹50,000 deduction above Sec 80C under Old Regime.",
        )
    )

    # HRA Sec 10(13A)
    if selected_regime == "new":
        items.append(
            DeductionEligibilityItem(
                section="Sec 10(13A)",
                title="House Rent Allowance (HRA) Exemption",
                status="ineligible",
                regime_applicability="old_only",
                claimed_amount=profile.annual_rent_paid,
                eligible_limit=None,
                allowed_estimate=_ZERO,
                remaining_headroom=None,
                legal_reference="Income-tax Act, 1961 — Sec 10(13A), Rule 2A",
                required_evidence=["Rent receipts / lease agreement", "Landlord PAN if annual rent > ₹1,00,000"],
                rationale="HRA exemption is not allowed under New Regime (Sec 115BAC).",
            )
        )
    elif (
        profile.annual_rent_paid is None
        or profile.basic_salary is None
        or profile.hra_received is None
        or profile.is_metro_city is None
    ):
        items.append(
            DeductionEligibilityItem(
                section="Sec 10(13A)",
                title="House Rent Allowance (HRA) Exemption",
                status="missing_evidence",
                regime_applicability="old_only",
                claimed_amount=profile.annual_rent_paid,
                eligible_limit=None,
                allowed_estimate=None,
                remaining_headroom=None,
                legal_reference="Income-tax Act, 1961 — Sec 10(13A), Rule 2A",
                required_evidence=["Basic salary", "HRA received", "Annual rent paid", "Metro/non-metro city", "Landlord PAN if > ₹1L"],
                rationale="Requires all 4 Rule 2A inputs (basic salary, HRA received, rent paid, metro flag).",
            )
        )
    else:
        lim = min(
            profile.hra_received,
            profile.basic_salary * (Decimal("0.50") if profile.is_metro_city else Decimal("0.40")),
            max(_ZERO, profile.annual_rent_paid - profile.basic_salary * Decimal("0.10")),
        )
        items.append(
            DeductionEligibilityItem(
                section="Sec 10(13A)",
                title="House Rent Allowance (HRA) Exemption",
                status="confirmed_eligible" if profile.confirmed_fields.get("annual_rent_paid") else "potentially_eligible",
                regime_applicability="old_only",
                claimed_amount=profile.annual_rent_paid,
                eligible_limit=lim,
                allowed_estimate=lim,
                remaining_headroom=_ZERO,
                legal_reference="Income-tax Act, 1961 — Sec 10(13A), Rule 2A",
                required_evidence=["Rent receipts / lease agreement", "Landlord PAN if annual rent > ₹1,00,000"],
                rationale="Computed using statutory Rule 2A 3-limb minimum.",
            )
        )

    # Employer NPS 80CCD(2) — applies to both regimes, needs review if sector/basic missing
    if profile.employer_nps_80ccd2 is not None and profile.employer_nps_80ccd2 > _ZERO:
        if profile.basic_salary is None or profile.employer_sector == "unknown":
            items.append(
                DeductionEligibilityItem(
                    section="Sec 80CCD(2)",
                    title="Employer NPS Contribution",
                    status="requires_professional_review",
                    regime_applicability="both",
                    claimed_amount=profile.employer_nps_80ccd2,
                    eligible_limit=None,
                    allowed_estimate=None,
                    remaining_headroom=None,
                    legal_reference="Income-tax Act, 1961 — Sec 80CCD(2)",
                    required_evidence=["Salary structure showing basic salary", "Employer sector confirmation (govt/private)"],
                    rationale="Limit depends on employer sector (14% new / 10% old for private; 14% govt) and basic salary.",
                )
            )
        else:
            pct = (
                pkg.employer_nps_80ccd2_pct_govt
                if profile.employer_sector == "government"
                else (pkg.employer_nps_80ccd2_pct_new_private if selected_regime == "new" else pkg.employer_nps_80ccd2_pct_old_private)
            )
            lim = profile.basic_salary * pct
            allowed = min(profile.employer_nps_80ccd2, lim)
            items.append(
                DeductionEligibilityItem(
                    section="Sec 80CCD(2)",
                    title="Employer NPS Contribution",
                    status="confirmed_eligible" if profile.confirmed_fields.get("employer_nps_80ccd2") else "potentially_eligible",
                    regime_applicability="both",
                    claimed_amount=profile.employer_nps_80ccd2,
                    eligible_limit=lim,
                    allowed_estimate=allowed,
                    remaining_headroom=max(_ZERO, lim - allowed),
                    legal_reference="Income-tax Act, 1961 — Sec 80CCD(2)",
                    required_evidence=["Form 16 Part B Sec 80CCD(2) line item", "Employer NPS statement"],
                    rationale=f"Allowed up to {int(pct * 100)}% of basic salary ({profile.employer_sector}) under {selected_regime} regime.",
                )
            )

    # Unimplemented house property loan interest (honestly marked unsupported)
    items.append(
        DeductionEligibilityItem(
            section="Sec 24(b)",
            title="Home Loan Interest Deduction",
            status="unsupported",
            regime_applicability="old_only",
            claimed_amount=None,
            eligible_limit=None,
            allowed_estimate=None,
            remaining_headroom=None,
            legal_reference="Income-tax Act, 1961 — Sec 24(b)",
            required_evidence=["Lender interest certificate", "Property occupancy classification"],
            rationale="House property calculations are outside Phase 3 scope; consult a qualified CA.",
        )
    )
    return items


def identify_deduction_gaps(
    profile: TaxProfileInput,
    *,
    selected_regime: TaxRegime = "old",
    allow_requires_review: bool = False,
) -> list[dict]:
    """Return actionable headroom items without fabricating marginal-rate savings."""
    elig = evaluate_deduction_eligibility(profile, selected_regime=selected_regime, allow_requires_review=allow_requires_review)
    return [
        {
            "section": e.section,
            "title": e.title,
            "status": e.status,
            "claimed": str(e.claimed_amount) if e.claimed_amount is not None else None,
            "limit": str(e.eligible_limit) if e.eligible_limit is not None else None,
            "remaining_headroom": str(e.remaining_headroom) if e.remaining_headroom is not None else None,
            "rationale": e.rationale,
            "legal_reference": e.legal_reference,
        }
        for e in elig
        if e.remaining_headroom is not None and e.remaining_headroom > _ZERO
        or e.status in ("missing_evidence", "requires_professional_review")
    ]
