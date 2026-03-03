from __future__ import annotations

from datetime import datetime, timezone

from house_hunting.dedupe import listing_fingerprint
from house_hunting.filters import (
    apply_filters,
    is_flatmate_listing,
    parse_price_inr,
)
from house_hunting.models import ListingRecord


def _record(text: str, price: int | None = None) -> ListingRecord:
    return ListingRecord(
        id="x1",
        source_type="group_post",
        source_url="https://facebook.com/groups/abc/posts/1",
        posted_at=datetime(2026, 3, 3, 8, 0, tzinfo=timezone.utc),
        discovered_at=datetime(2026, 3, 3, 8, 1, tzinfo=timezone.utc),
        raw_text_exact=text,
        price_inr=price,
        property_type_hint="unknown",
        locality_raw="",
        lat=None,
        lng=None,
        is_full_home_candidate=False,
        commute_bucket="uncertain",
        dedupe_fingerprint=listing_fingerprint("https://facebook.com/groups/abc/posts/1", text, price),
        run_id="r1",
        metadata_json="{}",
    )


def test_parse_price_inr_variants() -> None:
    assert parse_price_inr("Rent 25k near HSR") == 25000
    assert parse_price_inr("Rent Rs 25000 near Koramangala") == 25000
    assert parse_price_inr("Rent ₹25,000") == 25000


def test_flatmate_classifier() -> None:
    assert is_flatmate_listing("Need a flatmate for single occupancy")
    assert not is_flatmate_listing("1bhk house for rent")


def test_apply_filters_accepts_full_home() -> None:
    text = "1bhk house for rent in HSR layout. Rent 24k. Owner post"
    out = apply_filters(_record(text), max_budget_inr=25000, target_localities=("hsr", "koramangala"))
    assert out is not None
    assert out.price_inr == 24000


def test_apply_filters_rejects_shared() -> None:
    text = "Looking for flatmate in 2bhk near HSR. Rent 12k"
    out = apply_filters(_record(text), max_budget_inr=25000, target_localities=("hsr", "koramangala"))
    assert out is None


def test_apply_filters_rejects_above_budget() -> None:
    text = "2bhk house for rent in Koramangala at 30k"
    out = apply_filters(_record(text), max_budget_inr=25000, target_localities=("hsr", "koramangala"))
    assert out is None
