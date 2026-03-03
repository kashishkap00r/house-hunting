from __future__ import annotations

import base64
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import house_hunting.pipeline as pipeline
from house_hunting.config import Settings
from house_hunting.dedupe import listing_fingerprint
from house_hunting.models import ListingRecord
from house_hunting.scraper.facebook import ScrapeOutput


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        telegram_bot_token="token",
        telegram_chat_id="chat",
        fb_session_state_b64=base64.b64encode(b"{}").decode("ascii"),
        max_budget_inr=25000,
        target_localities=("hsr", "koramangala"),
        run_timezone="Asia/Kolkata",
        state_db_path=tmp_path / "state" / "listings.db",
        search_city_slug="bangalore",
        hourly_run_limit=60,
        crawl_headless=True,
        scrape_private_groups=False,
        marketplace_queries=("hsr 1bhk rent",),
        group_discovery_queries=("bangalore house rent",),
    )


def _listing(url: str, text: str, posted_hour: int) -> ListingRecord:
    posted_at = datetime(2026, 3, 3, posted_hour, 0, tzinfo=timezone.utc)
    return ListingRecord(
        id=url.rsplit("/", 1)[-1],
        source_type="marketplace",
        source_url=url,
        posted_at=posted_at,
        discovered_at=posted_at,
        raw_text_exact=text,
        price_inr=24000,
        property_type_hint="unknown",
        locality_raw="",
        lat=None,
        lng=None,
        is_full_home_candidate=False,
        commute_bucket="uncertain",
        dedupe_fingerprint=listing_fingerprint(url, text, 24000),
        run_id="r1",
        metadata_json="{}",
    )


def test_pipeline_newest_first_and_dedup(monkeypatch, tmp_path: Path) -> None:
    sent_batches: list[list[ListingRecord]] = []

    class FakeScraper:
        def __init__(self, *, session_state_path: str, headless: bool) -> None:
            self.session_state_path = session_state_path
            self.headless = headless

        def scrape_marketplace(self, *, city_slug: str, queries: tuple[str, ...], run_id: str) -> ScrapeOutput:
            return ScrapeOutput(
                listings=[
                    _listing("https://facebook.com/marketplace/item/1", "1bhk house for rent in HSR at 24k", 8),
                    _listing("https://facebook.com/marketplace/item/2", "1bhk house for rent in Koramangala at 24k", 10),
                ],
                warnings=[],
            )

        def scrape_groups(self, *, group_urls: list[str], run_id: str) -> ScrapeOutput:
            return ScrapeOutput(listings=[], warnings=[])

        def discover_groups(self, *, queries: tuple[str, ...]):
            return [], []

    def fake_send_digest(*, bot_token: str, chat_id: str, listings: list[ListingRecord], run_warnings=None) -> None:
        sent_batches.append(listings)

    monkeypatch.setattr(pipeline, "FacebookScraper", FakeScraper)
    monkeypatch.setattr(pipeline, "send_digest", fake_send_digest)
    monkeypatch.setattr(pipeline, "send_failure_alert", lambda **_: None)

    settings = _settings(tmp_path)

    first = pipeline.run_scrape_and_alert(settings)
    assert first.sent_total == 2
    assert len(sent_batches) == 1
    assert [item.source_url for item in sent_batches[0]] == [
        "https://facebook.com/marketplace/item/2",
        "https://facebook.com/marketplace/item/1",
    ]

    second = pipeline.run_scrape_and_alert(settings)
    assert second.sent_total == 0
    assert len(sent_batches) == 1


def test_discovery_marks_private_groups_disabled(monkeypatch, tmp_path: Path) -> None:
    class FakeScraper:
        def __init__(self, *, session_state_path: str, headless: bool) -> None:
            self.session_state_path = session_state_path
            self.headless = headless

        def discover_groups(self, *, queries: tuple[str, ...]):
            return [
                ("https://www.facebook.com/groups/public-group", "q1", False),
                ("https://www.facebook.com/groups/private-group", "q1", True),
            ], []

    monkeypatch.setattr(pipeline, "FacebookScraper", FakeScraper)

    settings = _settings(tmp_path)
    summary = pipeline.run_discover_groups(settings)
    assert summary.discovered_groups == 2

    conn = sqlite3.connect(settings.state_db_path)
    rows = conn.execute(
        "SELECT group_url, enabled, requires_membership FROM groups ORDER BY group_url"
    ).fetchall()
    conn.close()

    assert rows == [
        ("https://www.facebook.com/groups/private-group", 0, 1),
        ("https://www.facebook.com/groups/public-group", 1, 0),
    ]
