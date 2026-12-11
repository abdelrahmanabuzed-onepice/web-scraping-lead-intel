"""Corporate website social media profile finder and brand presence scanner."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.parse
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    atomic_write_text,
    read_safe_local_bytes,
    safe_fetch_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

PLATFORM_PATTERNS = {
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/(?:company|in)/[a-zA-Z0-9_-]+", re.I),
    "github": re.compile(r"https?://(?:www\.)?github\.com/[a-zA-Z0-9_-]+", re.I),
    "twitter": re.compile(r"https?://(?:www\.)?(?:twitter|x)\.com/[a-zA-Z0-9_]+", re.I),
    "youtube": re.compile(r"https?://(?:www\.)?youtube\.com/(?:c/|channel/|user/|@)[a-zA-Z0-9_-]+", re.I),
    "facebook": re.compile(r"https?://(?:www\.)?facebook\.com/[a-zA-Z0-9_.-]+", re.I),
    "instagram": re.compile(r"https?://(?:www\.)?instagram\.com/[a-zA-Z0-9_.-]+", re.I),
}


def _extract_profiles(html_text: str, base_url: str = "") -> Dict[str, List[str]]:
    """Scan raw HTML text and href links for company social profiles."""
    results: Dict[str, List[str]] = {k: [] for k in PLATFORM_PATTERNS}

    # Extract all href attributes
    hrefs = re.findall(r'href=[\'"]([^\'"]+)[\'"]', html_text, flags=re.IGNORECASE)
    all_links = set(hrefs)
    if base_url:
        all_links.update([urllib.parse.urljoin(base_url, h) for h in hrefs])

    # Also search full text for raw unlinked URLs
    for platform, pattern in PLATFORM_PATTERNS.items():
        found = set()
        for link in all_links:
            match = pattern.search(link)
            if match:
                found.add(match.group(0).rstrip("/"))
        for match in pattern.finditer(html_text):
            found.add(match.group(0).rstrip("/"))
        results[platform] = sorted(list(found))

    # Filter out empty platforms
    return {k: v for k, v in results.items() if v}


def execute_social_profile_finder(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Discover company social network profiles linked across SSRF-guarded URL or HTML file."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")
    if is_file or os.path.isfile(target):
        html_text = read_safe_local_bytes(target, label="target file").decode("utf-8", errors="replace")
        base_url = "http://localhost/"
    else:
        raw_bytes = safe_fetch_bytes(
            target,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        )
        html_text = raw_bytes.decode("utf-8", errors="replace")
        base_url = target

    profiles = _extract_profiles(html_text, base_url=base_url)

    result = {
        "status": "success",
        "target": sanitize_url_and_ips(target),
        "platforms_detected": len(profiles),
        "total_profiles_found": sum(len(v) for v in profiles.values()),
        "profiles": profiles,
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
        description="Corporate website social media profile finder and brand presence scanner."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--output", "-o", help="Path to write JSON discovery output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_social_profile_finder(
            target=args.target,
            is_file=args.file,
            output_path=args.output,
        )
        print(f"Found {res['total_profiles_found']} social links across {res['platforms_detected']} platforms on {res['target']}")
        for plat, links in res["profiles"].items():
            print(f"  {plat}: {', '.join(links)}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
