"""Configurable DOM content scraper using CSS selectors with SSRF protection, retry, and rate-limiting."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup

from web_scraping_lead_intel.tools._privacy import (
    atomic_write_text,
    read_safe_local_bytes,
    safe_fetch_bytes,
    sanitize_url_and_ips,
    validate_external_http_url,
    validate_safe_output_path,
)


def execute_dom_content_scraper(
    target: str,
    selector: str,
    attribute: Optional[str] = None,
    is_file: bool = False,
    retries: int = 2,
    delay_seconds: float = 0.5,
    output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Scrape text or attribute values matching specified CSS selectors safely."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if not isinstance(selector, str) or not selector.strip():
        raise ValueError("selector must be a non-empty string.")
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 0:
        raise ValueError("retries must be a non-negative integer.")
    if (
        isinstance(delay_seconds, bool)
        or not isinstance(delay_seconds, (int, float))
        or not math.isfinite(delay_seconds)
        or delay_seconds < 0
    ):
        raise ValueError("delay_seconds must be a non-negative finite number.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")

    html_text = ""

    if is_file or os.path.isfile(target):
        html_text = read_safe_local_bytes(target, label="target file").decode("utf-8", errors="replace")
    else:
        validate_external_http_url(target, allow_internal=allow_internal)
        max_attempts = min(max(0, int(retries)), 5) + 1
        last_error: Optional[Exception] = None
        for attempt in range(max_attempts):
            try:
                if attempt > 0 or delay_seconds > 0:
                    time.sleep(max(0.0, float(delay_seconds)))
                raw_bytes = safe_fetch_bytes(
                    target,
                    timeout=15.0,
                    allow_internal=allow_internal,
                    max_bytes=2 * 1024 * 1024,
                )
                html_text = raw_bytes.decode("utf-8", errors="replace")
                break
            except ValueError:
                raise
            except Exception as ex:
                last_error = ex
        if not html_text and last_error:
            raise last_error

    soup = BeautifulSoup(html_text, "html.parser")
    elements = soup.select(selector)

    matches: List[str] = []
    for el in elements:
        if attribute:
            val = el.get(attribute)
            if val:
                matches.append(val if isinstance(val, str) else " ".join(val))
        else:
            txt = el.get_text(separator=" ", strip=True)
            if txt:
                matches.append(txt)

    result = {
        "status": "success",
        "target": sanitize_url_and_ips(target),
        "selector": selector,
        "attribute": attribute,
        "matches_count": len(matches),
        "matches": matches,
    }

    if output_path:
        atomic_write_text(
            output_path,
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding="utf-8",
            newline="",
        )

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Configurable DOM content scraper using CSS selectors."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--selector", "-s", required=True, help="CSS selector expression")
    parser.add_argument("--attribute", "-a", help="Specific HTML attribute to extract instead of inner text")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--retries", "-r", type=int, default=2, help="Number of network retries")
    parser.add_argument("--output", "-o", help="Path to write JSON output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_dom_content_scraper(
            target=args.target,
            selector=args.selector,
            attribute=args.attribute,
            is_file=args.file,
            retries=args.retries,
            output_path=args.output,
        )
        print(f"Extracted {res['matches_count']} matches for selector '{res['selector']}' from {res['target']}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
