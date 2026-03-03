from __future__ import annotations

import argparse
import json
from pathlib import Path

from house_hunting.config import load_settings
from house_hunting.pipeline import run_discover_groups, run_scrape_and_alert
from house_hunting.scraper.login_export import export_session_state


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="House hunting scraper and Telegram alert runner")
    parser.add_argument(
        "--mode",
        choices=["scrape_and_alert", "discover_groups", "login_export"],
        default="scrape_and_alert",
    )
    parser.add_argument(
        "--session-output",
        default="state/fb_storage_state.json",
        help="Used with --mode login_export",
    )
    return parser


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if args.mode == "login_export":
        output_path = Path(args.session_output)
        encoded = export_session_state(output_path)
        print("Session state written to:", output_path)
        print("Set this as FB_SESSION_STATE_B64 secret:")
        print(encoded)
        return 0

    settings = load_settings()

    if args.mode == "discover_groups":
        summary = run_discover_groups(settings)
        print(
            json.dumps(
                {
                    "mode": args.mode,
                    "discovered_groups": summary.discovered_groups,
                    "warnings": summary.warnings or [],
                },
                indent=2,
            )
        )
        return 0

    summary = run_scrape_and_alert(settings)
    print(
        json.dumps(
            {
                "mode": args.mode,
                "scraped_total": summary.scraped_total,
                "filtered_total": summary.filtered_total,
                "sent_total": summary.sent_total,
                "reject_counts": summary.reject_counts or {},
                "scrape_stats": summary.scrape_stats or {},
                "warnings": summary.warnings or [],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
