from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from house_hunting.config import Settings, decode_session_state_to_file
from house_hunting.filters import evaluate_listing
from house_hunting.models import GroupSource, utcnow
from house_hunting.scraper.facebook import FacebookScraper
from house_hunting.storage import Storage
from house_hunting.telegram_client import send_digest, send_failure_alert


@dataclass(slots=True)
class RunSummary:
    discovered_groups: int = 0
    scraped_total: int = 0
    filtered_total: int = 0
    sent_total: int = 0
    reject_counts: dict[str, int] | None = None
    scrape_stats: dict[str, int] | None = None
    warnings: list[str] | None = None


def _session_state_file(settings: Settings) -> Path:
    if not settings.fb_session_state_b64:
        raise RuntimeError("FB_SESSION_STATE_B64 is required for scraping.")
    temp_dir = Path(tempfile.gettempdir()) / "house-hunting"
    output_path = temp_dir / "fb_storage_state.json"
    return decode_session_state_to_file(settings.fb_session_state_b64, output_path)


def run_discover_groups(settings: Settings) -> RunSummary:
    storage = Storage(settings.state_db_path)
    storage.init_schema()

    session_file = _session_state_file(settings)
    scraper = FacebookScraper(session_state_path=str(session_file), headless=settings.crawl_headless)
    discovered, warnings = scraper.discover_groups(queries=settings.group_discovery_queries)

    for group_url, query, requires_membership in discovered:
        storage.add_group_source(
            GroupSource(
                group_url=group_url,
                discovered_at=utcnow(),
                enabled=not requires_membership,
                requires_membership=requires_membership,
                source_query=query,
            )
        )
    storage.commit()
    storage.close()

    return RunSummary(discovered_groups=len(discovered), warnings=warnings)


def run_scrape_and_alert(settings: Settings) -> RunSummary:
    storage = Storage(settings.state_db_path)
    storage.init_schema()
    run_id = utcnow().strftime("%Y%m%d%H%M%S")

    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required.")

    session_file = _session_state_file(settings)
    scraper = FacebookScraper(session_state_path=str(session_file), headless=settings.crawl_headless)

    market = scraper.scrape_marketplace(
        city_slug=settings.search_city_slug,
        queries=settings.marketplace_queries,
        run_id=run_id,
    )

    group_sources = storage.list_enabled_groups()
    if not settings.scrape_private_groups:
        group_sources = [source for source in group_sources if not source.requires_membership]
    group_urls = [source.group_url for source in group_sources]
    group_output = scraper.scrape_groups(group_urls=group_urls, run_id=run_id) if group_urls else None

    scraped = market.listings + (group_output.listings if group_output else [])
    warnings = list(market.warnings)
    if group_output:
        warnings.extend(group_output.warnings)
    scrape_stats: dict[str, int] = {"enabled_groups_count": len(group_urls)}
    if market.stats:
        scrape_stats.update(market.stats)
    if group_output and group_output.stats:
        scrape_stats.update(group_output.stats)

    filtered = []
    reject_counts: dict[str, int] = {}
    for listing in scraped:
        kept, reason = evaluate_listing(
            listing,
            max_budget_inr=settings.max_budget_inr,
            target_localities=settings.target_localities,
        )
        if kept is None:
            if reason:
                reject_counts[reason] = reject_counts.get(reason, 0) + 1
            continue
        filtered.append(kept)
        storage.upsert_listing(kept)

    storage.commit()

    unsent = storage.get_unsent_listings(limit=settings.hourly_run_limit)

    if unsent:
        # Newest-first only, as requested.
        unsent.sort(key=lambda item: item.posted_at, reverse=True)
        send_digest(
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_chat_id,
            listings=unsent,
            run_warnings=warnings,
        )
        sent_at = utcnow()
        for listing in unsent:
            storage.mark_sent(listing, sent_at=sent_at)
        storage.commit()
    elif warnings:
        send_failure_alert(
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_chat_id,
            message="House hunting run had warnings but found no matches: " + " | ".join(warnings[:6]),
        )

    storage.close()

    return RunSummary(
        scraped_total=len(scraped),
        filtered_total=len(filtered),
        sent_total=len(unsent),
        reject_counts=reject_counts,
        scrape_stats=scrape_stats,
        warnings=warnings,
    )
