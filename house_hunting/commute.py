from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommuteHeuristic:
    locality: str
    bucket: str


LIKELY_LOCALITY_TOKENS = {
    "hsr", "hsr layout", "koramangala", "kormangala", "agara", "haralur", "bommanahalli", "jakkasandra",
}

UNCERTAIN_LOCALITY_TOKENS = {
    "bellandur", "btm", "btm layout", "sarjapur", "marathahalli", "electronic city", "ejipura", "silk board",
}


def infer_commute_bucket(locality_raw: str) -> str:
    value = locality_raw.lower().strip()
    if not value:
        return "uncertain"

    for token in LIKELY_LOCALITY_TOKENS:
        if token in value:
            return "likely_<30m"

    for token in UNCERTAIN_LOCALITY_TOKENS:
        if token in value:
            return "uncertain"

    return "unlikely"
