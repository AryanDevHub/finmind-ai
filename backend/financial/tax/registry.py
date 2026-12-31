"""registry.py — Versioned rule package registry with validation gate (never auto-activates drafts)."""
from __future__ import annotations

from backend.financial.tax.models import RulePackage
from backend.financial.tax.versions.fy_2024_25 import RULE_FY_2024_25
from backend.financial.tax.versions.fy_2025_26 import RULE_FY_2025_26
from backend.financial.tax.versions.fy_2026_27 import RULE_FY_2026_27

DEFAULT_FINANCIAL_YEAR = "FY 2025-26"

_ALL_PACKAGES: tuple[RulePackage, ...] = (
    RULE_FY_2024_25,
    RULE_FY_2025_26,
    RULE_FY_2026_27,
)

_BY_FY: dict[str, RulePackage] = {p.financial_year: p for p in _ALL_PACKAGES}


def normalize_fy(fy: str) -> str:
    return " ".join(fy.strip().upper().split()).replace("FY", "FY ").replace("  ", " ").strip()


def validate_rule_package(pkg: RulePackage) -> None:
    """Ensure slab monotonicity and basic statutory invariants before exposing a rule package."""
    for group_name, slabs in (
        ("new_slabs", pkg.new_slabs),
        ("old_slabs_below_60", pkg.old_slabs_below_60),
        ("old_slabs_senior", pkg.old_slabs_senior),
        ("old_slabs_super_senior", pkg.old_slabs_super_senior),
    ):
        prev = None
        for idx, s in enumerate(slabs):
            if s.upper_limit is None:
                if idx != len(slabs) - 1:
                    raise ValueError(f"{pkg.rule_id}.{group_name}: unbounded slab must be last")
            else:
                if prev is not None and s.upper_limit <= prev:
                    raise ValueError(f"{pkg.rule_id}.{group_name}: slab upper limits must strictly increase")
                prev = s.upper_limit
        if not slabs or slabs[-1].upper_limit is not None:
            raise ValueError(f"{pkg.rule_id}.{group_name}: final slab must be unbounded")


for _pkg in _ALL_PACKAGES:
    validate_rule_package(_pkg)


def list_supported_tax_periods(*, include_unverified: bool = True) -> list[dict]:
    out: list[dict] = []
    for p in _ALL_PACKAGES:
        if not include_unverified and p.status == "requires_review":
            continue
        out.append(
            {
                "rule_id": p.rule_id,
                "rule_version": p.rule_version,
                "financial_year": p.financial_year,
                "assessment_year": p.assessment_year,
                "legislation": p.legislation,
                "status": p.status,
                "effective_from": p.effective_from,
                "effective_to": p.effective_to,
                "professional_ca_review_completed": p.professional_ca_review_completed,
                "verification_notes": p.verification_notes,
                "source_urls": list(p.source_urls),
            }
        )
    return out


def get_rule_package(financial_year: str, *, allow_requires_review: bool = False) -> RulePackage:
    key = normalize_fy(financial_year)
    # Handle "FY2025-26" vs "FY 2025-26"
    if key.startswith("FY") and not key.startswith("FY "):
        key = f"FY {key[2:].strip()}"
    pkg = _BY_FY.get(key)
    if pkg is None:
        raise ValueError(f"Unsupported financial year: {financial_year!r}. Supported: {sorted(_BY_FY.keys())}")
    if pkg.status == "requires_review" and not allow_requires_review:
        raise PermissionError(
            f"Rule package for {pkg.financial_year} ({pkg.rule_id}) is status='requires_review' and is not "
            "activated for authoritative calculation pending Gazette/CA verification."
        )
    return pkg
