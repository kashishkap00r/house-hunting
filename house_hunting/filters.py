from __future__ import annotations

import re
from dataclasses import replace

from house_hunting.commute import infer_commute_bucket
from house_hunting.models import ListingRecord


_PRICE_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d{1,2}(?:[\.,]\d{1,2})?)\s*(k|l|lac|lakh)?\b|(?:₹|rs\.?|inr)\s*(\d{2,7})",
    re.IGNORECASE,
)

_FLATMATE_HINTS = {
    "flatmate",
    "roommate",
    "shared room",
    "sharing",
    "single occupancy",
    "double occupancy",
    "vacancy in",
    "replacement",
    "pg available",
}

_HOME_RENT_HINTS = {
    "for rent",
    "house for rent",
    "1bhk",
    "2bhk",
    "1 rk",
    "1rk",
    "independent house",
    "whole flat",
    "entire apartment",
}

_LOCALITY_HINTS = {
    "hsr",
    "hsr layout",
    "koramangala",
    "kormangala",
    "hsr sector",
    "agara",
    "jakkasandra",
    "haralur",
    "bda complex",
    "silk board",
    "ejipura",
}


def parse_price_inr(text: str) -> int | None:
    match = _PRICE_RE.search(text.replace(",", ""))
    if not match:
        return None

    if match.group(3):
        value = int(match.group(3))
        return value

    amount = float(match.group(1))
    scale = (match.group(2) or "").lower()
    if scale == "k":
        return int(amount * 1000)
    if scale in {"l", "lac", "lakh"}:
        return int(amount * 100000)
    return int(amount)


def infer_property_type(text: str) -> str:
    value = text.lower()
    if "1rk" in value or "1 rk" in value:
        return "1rk"
    if "1bhk" in value:
        return "1bhk"
    if "2bhk" in value:
        return "2bhk"
    return "unknown"


def is_flatmate_listing(text: str) -> bool:
    value = text.lower()
    return any(token in value for token in _FLATMATE_HINTS)


def is_full_home_candidate(text: str) -> bool:
    value = text.lower()
    if is_flatmate_listing(value):
        return False
    return any(token in value for token in _HOME_RENT_HINTS)


def extract_locality_hint(text: str) -> str:
    value = text.lower()
    for hint in sorted(_LOCALITY_HINTS, key=len, reverse=True):
        if hint in value:
            return hint
    return ""


def matches_target_localities(text: str, localities: tuple[str, ...]) -> bool:
    value = text.lower()
    return any(loc in value for loc in localities)


def apply_filters(record: ListingRecord, *, max_budget_inr: int, target_localities: tuple[str, ...]) -> ListingRecord | None:
    kept, _ = evaluate_listing(
        record,
        max_budget_inr=max_budget_inr,
        target_localities=target_localities,
    )
    return kept


def evaluate_listing(
    record: ListingRecord,
    *,
    max_budget_inr: int,
    target_localities: tuple[str, ...],
) -> tuple[ListingRecord | None, str | None]:
    full_home = is_full_home_candidate(record.raw_text_exact)
    if not full_home:
        return None, "not_full_home"

    price = record.price_inr if record.price_inr is not None else parse_price_inr(record.raw_text_exact)
    if price is None:
        return None, "price_missing"
    if price > max_budget_inr:
        return None, "price_too_high"

    locality = record.locality_raw or extract_locality_hint(record.raw_text_exact)
    combined_text = " ".join(filter(None, [record.raw_text_exact, locality]))
    if not matches_target_localities(combined_text, target_localities):
        return None, "outside_target_locality"

    commute_bucket = infer_commute_bucket(locality or record.raw_text_exact)
    if commute_bucket == "unlikely":
        return None, "commute_unlikely"

    return (
        replace(
            record,
            price_inr=price,
            property_type_hint=infer_property_type(record.raw_text_exact),
            locality_raw=locality,
            is_full_home_candidate=True,
            commute_bucket=commute_bucket,
        ),
        None,
    )
