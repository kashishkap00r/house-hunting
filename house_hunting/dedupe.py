from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qs, urlparse


_WHITESPACE_RE = re.compile(r"\s+")
_PHONE_RE = re.compile(r"(?:\+91|91)?[6-9]\d{9}")


def _clean_text(text: str) -> str:
    lowered = text.lower().strip()
    return _WHITESPACE_RE.sub(" ", lowered)


def _canonicalize_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    query = parse_qs(parsed.query)

    # Keep item identifiers when present, drop tracking params.
    keep_keys = ["id", "story_fbid", "post_id"]
    kept = []
    for key in keep_keys:
        if key in query and query[key]:
            kept.append(f"{key}={query[key][0]}")
    suffix = "&".join(kept)

    if suffix:
        return f"{parsed.scheme}://{parsed.netloc}{path}?{suffix}"
    return f"{parsed.scheme}://{parsed.netloc}{path}"


def listing_fingerprint(source_url: str, raw_text_exact: str, price_inr: int | None) -> str:
    canonical_url = _canonicalize_url(source_url)
    text = _clean_text(raw_text_exact)
    phone_numbers = sorted(set(_PHONE_RE.findall(text)))
    phone_part = "|".join(phone_numbers)
    seed = f"{canonical_url}||{text[:350]}||{price_inr or -1}||{phone_part}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()
