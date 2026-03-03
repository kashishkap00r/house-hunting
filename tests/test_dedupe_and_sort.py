from __future__ import annotations

from datetime import datetime, timezone

from house_hunting.dedupe import listing_fingerprint
from house_hunting.models import ListingRecord


def test_fingerprint_ignores_tracking_params() -> None:
    text = "1bhk for rent in hsr. call 9876543210"
    a = listing_fingerprint("https://www.facebook.com/marketplace/item/123?ref=share", text, 25000)
    b = listing_fingerprint("https://www.facebook.com/marketplace/item/123?referral_code=abc", text, 25000)
    assert a == b


def test_newest_first_sorting() -> None:
    items = [
        ListingRecord(
            id="1",
            source_type="marketplace",
            source_url="u1",
            posted_at=datetime(2026, 3, 3, 8, 0, tzinfo=timezone.utc),
            discovered_at=datetime(2026, 3, 3, 8, 0, tzinfo=timezone.utc),
            raw_text_exact="A",
            price_inr=20000,
            property_type_hint="1bhk",
            locality_raw="hsr",
            lat=None,
            lng=None,
            is_full_home_candidate=True,
            commute_bucket="likely_<30m",
            dedupe_fingerprint="f1",
            run_id="r1",
            metadata_json="{}",
        ),
        ListingRecord(
            id="2",
            source_type="marketplace",
            source_url="u2",
            posted_at=datetime(2026, 3, 3, 9, 0, tzinfo=timezone.utc),
            discovered_at=datetime(2026, 3, 3, 9, 0, tzinfo=timezone.utc),
            raw_text_exact="B",
            price_inr=22000,
            property_type_hint="1bhk",
            locality_raw="koramangala",
            lat=None,
            lng=None,
            is_full_home_candidate=True,
            commute_bucket="likely_<30m",
            dedupe_fingerprint="f2",
            run_id="r1",
            metadata_json="{}",
        ),
    ]

    items.sort(key=lambda x: x.posted_at, reverse=True)
    assert [item.id for item in items] == ["2", "1"]
