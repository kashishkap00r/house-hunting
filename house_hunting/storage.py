from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from house_hunting.models import GroupSource, ListingRecord, parse_iso_datetime


_SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS listings (
    id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    source_url TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    discovered_at TEXT NOT NULL,
    raw_text_exact TEXT NOT NULL,
    price_inr INTEGER,
    property_type_hint TEXT NOT NULL,
    locality_raw TEXT NOT NULL,
    lat REAL,
    lng REAL,
    is_full_home_candidate INTEGER NOT NULL,
    commute_bucket TEXT NOT NULL,
    dedupe_fingerprint TEXT NOT NULL,
    run_id TEXT NOT NULL,
    metadata_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_posted_at ON listings(posted_at DESC);
CREATE INDEX IF NOT EXISTS idx_listings_fingerprint ON listings(dedupe_fingerprint);

CREATE TABLE IF NOT EXISTS sent_alerts (
    dedupe_fingerprint TEXT PRIMARY KEY,
    listing_id TEXT NOT NULL,
    sent_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS groups (
    group_url TEXT PRIMARY KEY,
    discovered_at TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    requires_membership INTEGER NOT NULL DEFAULT 0,
    source_query TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row

    def init_schema(self) -> None:
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def upsert_listing(self, listing: ListingRecord) -> None:
        self.conn.execute(
            """
            INSERT INTO listings (
                id, source_type, source_url, posted_at, discovered_at,
                raw_text_exact, price_inr, property_type_hint, locality_raw,
                lat, lng, is_full_home_candidate, commute_bucket,
                dedupe_fingerprint, run_id, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                source_type = excluded.source_type,
                source_url = excluded.source_url,
                posted_at = excluded.posted_at,
                discovered_at = excluded.discovered_at,
                raw_text_exact = excluded.raw_text_exact,
                price_inr = excluded.price_inr,
                property_type_hint = excluded.property_type_hint,
                locality_raw = excluded.locality_raw,
                lat = excluded.lat,
                lng = excluded.lng,
                is_full_home_candidate = excluded.is_full_home_candidate,
                commute_bucket = excluded.commute_bucket,
                dedupe_fingerprint = excluded.dedupe_fingerprint,
                run_id = excluded.run_id,
                metadata_json = excluded.metadata_json
            """,
            (
                listing.id,
                listing.source_type,
                listing.source_url,
                listing.posted_at.isoformat(),
                listing.discovered_at.isoformat(),
                listing.raw_text_exact,
                listing.price_inr,
                listing.property_type_hint,
                listing.locality_raw,
                listing.lat,
                listing.lng,
                int(listing.is_full_home_candidate),
                listing.commute_bucket,
                listing.dedupe_fingerprint,
                listing.run_id,
                listing.metadata_json,
            ),
        )

    def get_unsent_listings(self, limit: int) -> list[ListingRecord]:
        rows = self.conn.execute(
            """
            SELECT l.*
            FROM listings l
            LEFT JOIN sent_alerts s
                ON s.dedupe_fingerprint = l.dedupe_fingerprint
            WHERE s.dedupe_fingerprint IS NULL
            ORDER BY l.posted_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [self._row_to_listing(row) for row in rows]

    def mark_sent(self, listing: ListingRecord, sent_at: datetime) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO sent_alerts (dedupe_fingerprint, listing_id, sent_at)
            VALUES (?, ?, ?)
            """,
            (listing.dedupe_fingerprint, listing.id, sent_at.isoformat()),
        )

    def add_group_source(self, group: GroupSource) -> None:
        self.conn.execute(
            """
            INSERT INTO groups (group_url, discovered_at, enabled, requires_membership, source_query)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(group_url) DO UPDATE SET
                enabled = excluded.enabled,
                requires_membership = excluded.requires_membership,
                source_query = excluded.source_query
            """,
            (
                group.group_url,
                group.discovered_at.isoformat(),
                int(group.enabled),
                int(group.requires_membership),
                group.source_query,
            ),
        )

    def list_enabled_groups(self) -> list[GroupSource]:
        rows = self.conn.execute(
            """
            SELECT group_url, discovered_at, enabled, requires_membership, source_query
            FROM groups
            WHERE enabled = 1
            ORDER BY discovered_at DESC
            """
        ).fetchall()
        return [
            GroupSource(
                group_url=row["group_url"],
                discovered_at=parse_iso_datetime(row["discovered_at"]),
                enabled=bool(row["enabled"]),
                requires_membership=bool(row["requires_membership"]),
                source_query=row["source_query"],
            )
            for row in rows
        ]

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    @staticmethod
    def _row_to_listing(row: sqlite3.Row) -> ListingRecord:
        return ListingRecord(
            id=row["id"],
            source_type=row["source_type"],
            source_url=row["source_url"],
            posted_at=parse_iso_datetime(row["posted_at"]),
            discovered_at=parse_iso_datetime(row["discovered_at"]),
            raw_text_exact=row["raw_text_exact"],
            price_inr=row["price_inr"],
            property_type_hint=row["property_type_hint"],
            locality_raw=row["locality_raw"],
            lat=row["lat"],
            lng=row["lng"],
            is_full_home_candidate=bool(row["is_full_home_candidate"]),
            commute_bucket=row["commute_bucket"],
            dedupe_fingerprint=row["dedupe_fingerprint"],
            run_id=row["run_id"],
            metadata_json=row["metadata_json"],
        )
