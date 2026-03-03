# house-hunting

Scrape Facebook Marketplace + rental groups and send hourly Telegram alerts for full-home rentals under 25k near HSR/Koramangala.

## Features

- Standalone project (not tied to `financeradar`)
- Facebook Marketplace scraping
- Facebook group post scraping for public and already-joined groups
- Daily group discovery job
- Full-home rental filtering (excludes flatmate/shared posts)
- Budget filter (`<= 25000`)
- Area filter (`hsr`, `koramangala`)
- Free commute proxy (`likely_<30m` / `uncertain` / `unlikely`)
- Newest-first ordering only
- Telegram private chat digest with exact captured post text
- SQLite state for dedupe and sent-tracking

## Project layout

```text
house-hunting/
  house_hunting/
    config.py
    pipeline.py
    run.py
    filters.py
    storage.py
    telegram_client.py
    scraper/
      facebook.py
      login_export.py
  tests/
  .github/workflows/
```

## Local setup

```bash
cd /home/kashish.kapoor/house-hunting
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
playwright install chromium
```

## One-time Facebook session export

This opens a real browser so you can login manually.

```bash
house-hunting --mode login_export --session-output state/fb_storage_state.json
```

Copy the printed base64 value into GitHub Actions secret `FB_SESSION_STATE_B64`.

## Environment variables

Set as GitHub repo secrets or local env:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`
- `FB_SESSION_STATE_B64`

Optional vars:

- `MAX_BUDGET_INR` (default `25000`)
- `TARGET_LOCALITIES` (default `hsr,koramangala`)
- `RUN_TIMEZONE` (default `Asia/Kolkata`)
- `STATE_DB_PATH` (default `state/listings.db`)
- `SEARCH_CITY_SLUG` (default `bangalore`)
- `HOURLY_RUN_LIMIT` (default `60`)
- `CRAWL_HEADLESS` (default `true`)
- `SCRAPE_PRIVATE_GROUPS` (default `false`)
- `MARKETPLACE_QUERIES`
- `GROUP_DISCOVERY_QUERIES`

## Run modes

```bash
# Discover new groups and save to DB
house-hunting --mode discover_groups

# Scrape + filter + send Telegram digest
house-hunting --mode scrape_and_alert
```

## GitHub Actions

- `hourly-scrape.yml` runs every hour.
- `daily-discover.yml` runs once daily.
- Both workflows persist `state/listings.db` by committing `state/` back to the repo when changed.

### Private group behavior

Discovered groups marked as private are stored with `requires_membership=true` and disabled by default to avoid noisy failures.
If your account is already a member and you want to scrape them, set `SCRAPE_PRIVATE_GROUPS=true`.

## Notes

- Facebook markup changes regularly. Scraper selectors are best-effort and fail soft.
- Private groups require your account to be a member.
- Alerts preserve exact captured post text and do not rewrite content.
