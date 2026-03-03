from __future__ import annotations

from datetime import datetime, timezone

from house_hunting.models import ListingRecord
from house_hunting.telegram_client import build_digest_message


def test_digest_preserves_exact_text() -> None:
    raw = "1bhk for rent in HSR\nNo brokerage\nCall me"
    item = ListingRecord(
        id="1",
        source_type="group_post",
        source_url="https://facebook.com/groups/abc/posts/1",
        posted_at=datetime(2026, 3, 3, 8, 0, tzinfo=timezone.utc),
        discovered_at=datetime(2026, 3, 3, 8, 1, tzinfo=timezone.utc),
        raw_text_exact=raw,
        price_inr=24000,
        property_type_hint="1bhk",
        locality_raw="hsr",
        lat=None,
        lng=None,
        is_full_home_candidate=True,
        commute_bucket="likely_<30m",
        dedupe_fingerprint="f1",
        run_id="r1",
        metadata_json="{}",
    )

    message = build_digest_message([item])
    assert "1bhk for rent in HSR" in message
    assert "No brokerage" in message
    assert "Call me" in message
