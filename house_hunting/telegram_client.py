from __future__ import annotations

import html
from datetime import datetime, timezone

import requests

from house_hunting.models import ListingRecord


def _chunk_text(text: str, max_len: int = 3900) -> list[str]:
    chunks: list[str] = []
    current = []
    current_len = 0
    for line in text.splitlines(keepends=True):
        if current_len + len(line) > max_len and current:
            chunks.append("".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line)
    if current:
        chunks.append("".join(current))
    return chunks


def _format_listing(idx: int, listing: ListingRecord) -> str:
    posted = listing.posted_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    price = f"₹{listing.price_inr}" if listing.price_inr is not None else "Price: not parsed"
    locality = listing.locality_raw or "locality not parsed"
    body = listing.raw_text_exact.strip() or "(empty post body captured)"

    # Keep exact captured text, escape only for Telegram HTML transport.
    escaped_body = html.escape(body)
    escaped_url = html.escape(listing.source_url)
    return (
        f"<b>{idx}. {posted}</b>\n"
        f"Source: {html.escape(listing.source_type)}\n"
        f"{html.escape(price)} | {html.escape(locality)}\n"
        f"{escaped_body}\n"
        f"Link: {escaped_url}\n"
    )


def build_digest_message(listings: list[ListingRecord]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"<b>House Hunting Digest</b>\nRun: {now}\nMatches: {len(listings)}\n"]
    for idx, listing in enumerate(listings, start=1):
        lines.append(_format_listing(idx, listing))
        lines.append("\n")
    return "".join(lines).strip()


def send_digest(
    *,
    bot_token: str,
    chat_id: str,
    listings: list[ListingRecord],
    run_warnings: list[str] | None = None,
) -> None:
    if not listings and not run_warnings:
        return

    message = build_digest_message(listings)
    if run_warnings:
        warning_line = "\nWarnings: " + " | ".join(run_warnings[:6])
        message = f"{message}{html.escape(warning_line)}"

    chunks = _chunk_text(message)
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

    for chunk in chunks:
        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=30,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Telegram send failed: {response.status_code} {response.text}")


def send_failure_alert(*, bot_token: str, chat_id: str, message: str) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    response = requests.post(
        url,
        json={"chat_id": chat_id, "text": message, "disable_web_page_preview": True},
        timeout=30,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Telegram alert failed: {response.status_code} {response.text}")
