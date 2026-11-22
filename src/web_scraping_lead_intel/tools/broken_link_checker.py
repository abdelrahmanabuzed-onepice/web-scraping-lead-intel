"""Concurrent hyperlink health auditor detecting dead links, 404 responses, and redirect chains."""

import argparse
import concurrent.futures
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


def _extract_links_from_html(html_text: str, base_url: str) -> List[str]:
    """Find all unique absolute URLs from anchor tags in HTML."""
    raw_hrefs = re.findall(r'<a\s+[^>]*href=[\'"]([^\'"]+)[\'"]', html_text, flags=re.IGNORECASE)
    links = set()
    for href in raw_hrefs:
        href = href.strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        full_url = urllib.parse.urljoin(base_url, href)
        if full_url.startswith(("http://", "https://")):
            links.add(full_url)
    return sorted(list(links))


def _check_single_url(url: str, timeout: int = 5) -> Dict[str, Any]:
    """Audit single URL response status and redirect destinations."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {
                "url": url,
                "status_code": resp.getcode(),
                "alive": 200 <= resp.getcode() < 400,
                "final_url": resp.geturl(),
                "redirected": resp.geturl() != url,
                "error": None,
            }
    except urllib.error.HTTPError as err:
        return {
            "url": url,
            "status_code": err.code,
            "alive": False,
            "final_url": url,
            "redirected": False,
            "error": f"HTTP {err.code}: {err.reason}",
        }
    except Exception as ex:
        # Fallback to GET in case server blocks HEAD
        try:
            req_get = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
            )
            with urllib.request.urlopen(req_get, timeout=timeout) as resp:
                return {
                    "url": url,
                    "status_code": resp.getcode(),
                    "alive": 200 <= resp.getcode() < 400,
                    "final_url": resp.geturl(),
                    "redirected": resp.geturl() != url,
                    "error": None,
                }
        except Exception as ex2:
            return {
                "url": url,
                "status_code": 0,
                "alive": False,
                "final_url": url,
                "redirected": False,
                "error": str(ex2),
            }


def execute_broken_link_checker(
    target: str,
    is_file: bool = False,
    max_workers: int = 5,
    timeout: int = 5,
    output_path: Optional[str] = None,
    link_list: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Scan and verify accessibility of embedded or provided links.

    Args:
        target: Target URL or HTML file to crawl links from.
        is_file: Treat target as local file.
        max_workers: Concurrent thread pool size.
        timeout: Socket request timeout in seconds.
        output_path: Optional destination to write JSON audit report.
        link_list: Optional direct list of URLs to verify (skips page extraction).

    Returns:
        Structured audit report with dead and healthy link metrics.
    """
    if link_list:
        urls_to_check = link_list
    else:
        if is_file or os.path.isfile(target):
            if not os.path.isfile(target):
                raise FileNotFoundError(f"Local file not found: {target}")
            with open(target, mode="r", encoding="utf-8", errors="replace") as f:
                html_text = f.read()
            base_url = "http://localhost/"
        else:
            req = urllib.request.Request(
                target,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                html_text = resp.read().decode("utf-8", errors="replace")
            base_url = target

        urls_to_check = _extract_links_from_html(html_text, base_url)

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(_check_single_url, u, timeout): u for u in urls_to_check}
        for future in concurrent.futures.as_completed(future_map):
            results.append(future.result())

    healthy = [r for r in results if r["alive"]]
    broken = [r for r in results if not r["alive"]]

    summary = {
        "status": "success",
        "target": target,
        "total_links_checked": len(results),
        "healthy_count": len(healthy),
        "broken_count": len(broken),
        "broken_links": broken,
        "results": results,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(summary, out_f, indent=2)

    return summary


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Concurrent hyperlink health auditor detecting dead links and 404 responses."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--workers", "-w", type=int, default=5, help="Concurrent worker thread count")
    parser.add_argument("--timeout", type=int, default=5, help="Request timeout seconds")
    parser.add_argument("--output", "-o", help="Path to write JSON audit report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_broken_link_checker(
            target=args.target,
            is_file=args.file,
            max_workers=args.workers,
            timeout=args.timeout,
            output_path=args.output,
        )
        print(f"Checked {res['total_links_checked']} links: {res['healthy_count']} healthy, {res['broken_count']} broken")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
