from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_chat_id: str
    fb_session_state_b64: str
    max_budget_inr: int
    target_localities: tuple[str, ...]
    run_timezone: str
    state_db_path: Path
    search_city_slug: str
    hourly_run_limit: int
    crawl_headless: bool
    scrape_private_groups: bool
    marketplace_queries: tuple[str, ...]
    group_discovery_queries: tuple[str, ...]


def _read_bool_env(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    localities = os.getenv("TARGET_LOCALITIES", "hsr,koramangala")
    marketplace_queries = os.getenv(
        "MARKETPLACE_QUERIES",
        "hsr 1bhk rent,koramangala 1bhk rent,hsr 2bhk rent,koramangala 2bhk rent",
    )
    discovery_queries = os.getenv(
        "GROUP_DISCOVERY_QUERIES",
        "bangalore house rent,hsr house rent,koramangala house rent,bangalore rentals",
    )

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        fb_session_state_b64=os.getenv("FB_SESSION_STATE_B64", "").strip(),
        max_budget_inr=int(os.getenv("MAX_BUDGET_INR", "25000")),
        target_localities=tuple(part.strip().lower() for part in localities.split(",") if part.strip()),
        run_timezone=os.getenv("RUN_TIMEZONE", "Asia/Kolkata").strip(),
        state_db_path=Path(os.getenv("STATE_DB_PATH", "state/listings.db")),
        search_city_slug=os.getenv("SEARCH_CITY_SLUG", "bangalore").strip(),
        hourly_run_limit=int(os.getenv("HOURLY_RUN_LIMIT", "60")),
        crawl_headless=_read_bool_env("CRAWL_HEADLESS", True),
        scrape_private_groups=_read_bool_env("SCRAPE_PRIVATE_GROUPS", False),
        marketplace_queries=tuple(part.strip() for part in marketplace_queries.split(",") if part.strip()),
        group_discovery_queries=tuple(part.strip() for part in discovery_queries.split(",") if part.strip()),
    )


def decode_session_state_to_file(encoded: str, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    decoded = base64.b64decode(encoded)
    output_path.write_bytes(decoded)
    return output_path
