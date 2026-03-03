from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(slots=True)
class ListingRecord:
    id: str
    source_type: str
    source_url: str
    posted_at: datetime
    discovered_at: datetime
    raw_text_exact: str
    price_inr: int | None
    property_type_hint: str
    locality_raw: str
    lat: float | None
    lng: float | None
    is_full_home_candidate: bool
    commute_bucket: str
    dedupe_fingerprint: str
    run_id: str
    metadata_json: str = "{}"


@dataclass(slots=True)
class GroupSource:
    group_url: str
    discovered_at: datetime
    enabled: bool
    requires_membership: bool
    source_query: str


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso_datetime(value: str) -> datetime:
    # Normalize trailing Z into Python-compatible +00:00.
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def normalize_metadata(value: dict[str, Any] | None) -> str:
    if not value:
        return "{}"
    import json

    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)
