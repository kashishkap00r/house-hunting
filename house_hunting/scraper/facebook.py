from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from house_hunting.dedupe import listing_fingerprint
from house_hunting.filters import parse_price_inr
from house_hunting.models import ListingRecord, utcnow


_RELATIVE_TIME_RE = re.compile(r"(\d+)\s*(m|min|minute|h|hr|hour|d|day)s?\s*ago", re.IGNORECASE)


@dataclass(slots=True)
class ScrapeOutput:
    listings: list[ListingRecord]
    warnings: list[str]
    stats: dict[str, int] | None = None


class FacebookScraper:
    def __init__(self, *, session_state_path: str, headless: bool = True) -> None:
        self.session_state_path = session_state_path
        self.headless = headless

    def _import_playwright(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install -e . && playwright install chromium"
            ) from exc
        return sync_playwright

    def scrape_marketplace(self, *, city_slug: str, queries: tuple[str, ...], run_id: str) -> ScrapeOutput:
        sync_playwright = self._import_playwright()
        listings: list[ListingRecord] = []
        warnings: list[str] = []
        stats = {
            "market_queries_total": 0,
            "market_queries_logged_out": 0,
            "market_cards_total": 0,
        }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            context = browser.new_context(storage_state=self.session_state_path)
            page = context.new_page()

            for query in queries:
                stats["market_queries_total"] += 1
                url = (
                    f"https://www.facebook.com/marketplace/{city_slug}/propertyrentals"
                    f"?query={quote(query)}"
                )
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    if self._looks_logged_out(page):
                        stats["market_queries_logged_out"] += 1
                        warnings.append(f"marketplace query appears logged out '{query}'")
                        continue
                    cards = self._collect_marketplace_cards(page)
                    stats["market_cards_total"] += len(cards)
                    for card in cards:
                        listing = self._build_listing(
                            source_type="marketplace",
                            source_url=card["url"],
                            text=card["text"],
                            posted_at_text=card.get("posted_text", ""),
                            run_id=run_id,
                        )
                        listings.append(listing)
                except Exception as exc:  # pragma: no cover - depends on live web
                    warnings.append(f"marketplace query failed '{query}': {exc}")

            context.close()
            browser.close()

        return ScrapeOutput(listings=listings, warnings=warnings, stats=stats)

    def scrape_groups(self, *, group_urls: list[str], run_id: str) -> ScrapeOutput:
        sync_playwright = self._import_playwright()
        listings: list[ListingRecord] = []
        warnings: list[str] = []
        stats = {
            "group_urls_total": len(group_urls),
            "group_urls_logged_out": 0,
            "group_post_links_total": 0,
        }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            context = browser.new_context(storage_state=self.session_state_path)
            page = context.new_page()

            for group_url in group_urls:
                try:
                    page.goto(group_url, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    if self._looks_logged_out(page):
                        stats["group_urls_logged_out"] += 1
                        warnings.append(f"group page appears logged out '{group_url}'")
                        continue
                    post_links = self._collect_group_post_links(page)
                    stats["group_post_links_total"] += len(post_links)
                    for post_url in post_links:
                        text, posted_hint = self._extract_group_post_text(page, post_url)
                        if not text:
                            continue
                        listings.append(
                            self._build_listing(
                                source_type="group_post",
                                source_url=post_url,
                                text=text,
                                posted_at_text=posted_hint,
                                run_id=run_id,
                            )
                        )
                except Exception as exc:  # pragma: no cover - depends on live web
                    warnings.append(f"group scrape failed '{group_url}': {exc}")

            context.close()
            browser.close()

        return ScrapeOutput(listings=listings, warnings=warnings, stats=stats)

    def discover_groups(self, *, queries: tuple[str, ...]) -> tuple[list[tuple[str, str, bool]], list[str]]:
        sync_playwright = self._import_playwright()
        discovered: dict[str, tuple[str, bool]] = {}
        warnings: list[str] = []

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=self.headless)
            context = browser.new_context(storage_state=self.session_state_path)
            page = context.new_page()

            for query in queries:
                url = f"https://www.facebook.com/search/groups/?q={quote(query)}"
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(2500)
                    for group_url, requires_membership in self._collect_group_links(page):
                        if group_url in discovered:
                            previous_query, previous_private = discovered[group_url]
                            discovered[group_url] = (previous_query, previous_private or requires_membership)
                        else:
                            discovered[group_url] = (query, requires_membership)
                except Exception as exc:  # pragma: no cover - depends on live web
                    warnings.append(f"group discovery failed '{query}': {exc}")

            context.close()
            browser.close()

        items = [
            (group_url, query, requires_membership)
            for group_url, (query, requires_membership) in discovered.items()
        ]
        return sorted(items, key=lambda item: item[0]), warnings

    @staticmethod
    def _looks_logged_out(page) -> bool:
        url = (page.url or "").lower()
        if "/login" in url:
            return True
        if "checkpoint" in url:
            return True
        if page.query_selector("input[name='email']") is not None:
            return True
        if page.query_selector("input[name='pass']") is not None:
            return True
        return False

    @staticmethod
    def _collect_marketplace_cards(page) -> list[dict[str, str]]:
        anchors = page.query_selector_all("a[href*='/marketplace/item/']")
        cards: list[dict[str, str]] = []
        seen: set[str] = set()
        for anchor in anchors[:120]:
            href = anchor.get_attribute("href")
            if not href:
                continue
            url = FacebookScraper._absolute_fb_url(href)
            if url in seen:
                continue
            seen.add(url)

            text = ""
            posted_text = ""
            try:
                text = anchor.evaluate(
                    """
                    el => {
                      const card = el.closest('[role="article"]') || el.closest('div');
                      return (card?.innerText || el.innerText || '').trim();
                    }
                    """
                )
            except Exception:
                text = ""

            if text:
                lines = [line.strip() for line in text.split("\n") if line.strip()]
                # Python extraction for relative-time token.
                for line in lines:
                    if _RELATIVE_TIME_RE.search(line):
                        posted_text = line
                        break

            cards.append({"url": url, "text": text or "", "posted_text": posted_text})
        return cards

    @staticmethod
    def _collect_group_post_links(page) -> list[str]:
        anchors = page.query_selector_all("a[href*='/groups/'][href*='/posts/']")
        links: list[str] = []
        seen: set[str] = set()
        for anchor in anchors[:120]:
            href = anchor.get_attribute("href")
            if not href:
                continue
            url = FacebookScraper._absolute_fb_url(href)
            if url in seen:
                continue
            seen.add(url)
            links.append(url)
        return links

    @staticmethod
    def _extract_group_post_text(page, post_url: str) -> tuple[str, str]:
        page.goto(post_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(1500)

        selectors = [
            "div[data-ad-comet-preview='message']",
            "div[data-ad-preview='message']",
            "div[role='article'] div[dir='auto']",
        ]

        chunks: list[str] = []
        for selector in selectors:
            nodes = page.query_selector_all(selector)
            for node in nodes:
                text = (node.inner_text() or "").strip()
                if text and text not in chunks:
                    chunks.append(text)
            if chunks:
                break

        posted_hint = ""
        time_nodes = page.query_selector_all("a[aria-label*='ago'], span[aria-label*='ago']")
        for node in time_nodes[:3]:
            label = node.get_attribute("aria-label") or ""
            if label:
                posted_hint = label
                break

        full_text = "\n".join(chunks).strip()
        return full_text, posted_hint

    @staticmethod
    def _collect_group_links(page) -> list[tuple[str, bool]]:
        anchors = page.query_selector_all("a[href*='/groups/']")
        links: list[tuple[str, bool]] = []
        seen: set[str] = set()
        for anchor in anchors[:200]:
            href = anchor.get_attribute("href")
            if not href:
                continue
            if "/posts/" in href:
                continue
            url = FacebookScraper._absolute_fb_url(href)
            if "/groups/" not in url:
                continue
            # Canonicalize group URL to root path.
            parts = url.split("/groups/")
            if len(parts) != 2:
                continue
            slug = parts[1].split("/")[0]
            if not slug:
                continue
            canonical = f"https://www.facebook.com/groups/{slug}"
            if canonical in seen:
                continue
            seen.add(canonical)
            requires_membership = False
            try:
                card_text = anchor.evaluate(
                    """
                    el => {
                      const card = el.closest('[role="article"]') || el.closest('div');
                      return (card?.innerText || '').toLowerCase();
                    }
                    """
                )
                requires_membership = "private group" in card_text
            except Exception:
                requires_membership = False
            links.append((canonical, requires_membership))
        return links

    @staticmethod
    def _absolute_fb_url(href: str) -> str:
        if href.startswith("http://") or href.startswith("https://"):
            return href
        if href.startswith("/"):
            return f"https://www.facebook.com{href}"
        return f"https://www.facebook.com/{href}"

    @staticmethod
    def _parse_relative_time(value: str):
        now = utcnow()
        match = _RELATIVE_TIME_RE.search(value)
        if not match:
            return now

        amount = int(match.group(1))
        unit = match.group(2).lower()
        if unit.startswith("m"):
            return now - timedelta(minutes=amount)
        if unit.startswith("h"):
            return now - timedelta(hours=amount)
        return now - timedelta(days=amount)

    def _build_listing(
        self,
        *,
        source_type: str,
        source_url: str,
        text: str,
        posted_at_text: str,
        run_id: str,
    ) -> ListingRecord:
        discovered_at = utcnow()
        posted_at = self._parse_relative_time(posted_at_text) if posted_at_text else discovered_at
        listing_id = hashlib.sha1(source_url.encode("utf-8")).hexdigest()
        price = parse_price_inr(text)
        fingerprint = listing_fingerprint(source_url, text, price)

        return ListingRecord(
            id=listing_id,
            source_type=source_type,
            source_url=source_url,
            posted_at=posted_at,
            discovered_at=discovered_at,
            raw_text_exact=text,
            price_inr=price,
            property_type_hint="unknown",
            locality_raw="",
            lat=None,
            lng=None,
            is_full_home_candidate=False,
            commute_bucket="uncertain",
            dedupe_fingerprint=fingerprint,
            run_id=run_id,
            metadata_json='{}',
        )
