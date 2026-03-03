from __future__ import annotations

import base64
from pathlib import Path


def export_session_state(output_path: Path) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install -e . && playwright install chromium"
        ) from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://www.facebook.com", wait_until="domcontentloaded")

        print("Login to Facebook in the opened browser window.")
        print("After home feed loads, press Enter in this terminal to save session state.")
        input()

        context.storage_state(path=str(output_path))
        context.close()
        browser.close()

    encoded = base64.b64encode(output_path.read_bytes()).decode("ascii")
    return encoded
