"""Configurable DOM content scraper using CSS selectors with retry and rate-limiting controls."""

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup


def execute_dom_content_scraper(
    target: str,
    selector: str,
    attribute: Optional[str] = None,
    is_file: bool = False,
    retries: int = 2,
    delay_seconds: float = 0.5,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Scrape text or attribute values matching specified CSS selectors.

    Args:
        target: Web URL or local HTML file path.
        selector: CSS selector expression (e.g. 'div.article-body p', 'h1.title').
        attribute: Optional HTML attribute to extract instead of inner text (e.g. 'href', 'src').
        is_file: Treat target as local file.
        retries: Number of retry attempts on network failures.
        delay_seconds: Inter-request pacing interval.
        output_path: Optional destination to write JSON output.

    Returns:
        Structured dictionary listing extracted match elements.
    """
    html_text = ""

    if is_file or os.path.isfile(target):
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Local file not found: {target}")
        with open(target, mode="r", encoding="utf-8", errors="replace") as f:
            html_text = f.read()
    else:
        import urllib.request
        last_error = None
        for attempt in range(retries + 1):
            try:
                time.sleep(delay_seconds)
                req = urllib.request.Request(
                    target,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    html_text = resp.read().decode("utf-8", errors="replace")
                break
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
        "target": target,
        "selector": selector,
        "attribute": attribute,
        "matches_count": len(matches),
        "matches": matches,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
