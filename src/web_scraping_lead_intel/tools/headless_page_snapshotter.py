"""Webpage DOM snapshotter and asset archiver with HTTP and headless engine fallback."""

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional


def execute_headless_page_snapshotter(
    target: str,
    output_html_path: str,
    screenshot_path: Optional[str] = None,
    timeout: int = 15,
) -> Dict[str, Any]:
    """Capture full DOM structure snapshot and optional visual frame.

    Args:
        target: Target URL to snapshot.
        output_html_path: File path to save DOM snapshot HTML.
        screenshot_path: Optional destination to save screenshot PNG.
        timeout: Maximum duration in seconds.

    Returns:
        Structured dictionary reporting snapshot status and byte size.
    """
    engine_used = "http_stream"
    html_content = ""
    screenshot_captured = False

    # Attempt Playwright if installed and configured
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(target, timeout=timeout * 1000)
            html_content = page.content()
            if screenshot_path:
                os.makedirs(os.path.dirname(os.path.abspath(screenshot_path)) or ".", exist_ok=True)
                page.screenshot(path=screenshot_path)
                screenshot_captured = True
            browser.close()
            engine_used = "playwright_chromium"
    except Exception:
        # Resilient fallback via standard HTTP stream
        import urllib.request
        req = urllib.request.Request(
            target,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html_content = resp.read().decode("utf-8", errors="replace")
        engine_used = "http_fallback"

    os.makedirs(os.path.dirname(os.path.abspath(output_html_path)) or ".", exist_ok=True)
    with open(output_html_path, "w", encoding="utf-8") as out_f:
        out_f.write(html_content)

    return {
        "status": "success",
        "target": target,
        "engine": engine_used,
        "html_snapshot_path": output_html_path,
        "html_bytes": len(html_content.encode("utf-8")),
        "screenshot_captured": screenshot_captured,
        "screenshot_path": screenshot_path if screenshot_captured else None,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Webpage DOM snapshotter and asset archiver with HTTP and headless engine fallback."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL to capture")
    parser.add_argument("--output-html", "-o", required=True, help="Path to write DOM HTML snapshot")
    parser.add_argument("--screenshot", "-s", help="Optional path to write screenshot image")
    parser.add_argument("--timeout", type=int, default=15, help="Request timeout seconds")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_headless_page_snapshotter(
            target=args.target,
            output_html_path=args.output_html,
            screenshot_path=args.screenshot,
            timeout=args.timeout,
        )
        print(f"Captured DOM snapshot via {res['engine']} ({res['html_bytes']} bytes) -> {res['html_snapshot_path']}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
