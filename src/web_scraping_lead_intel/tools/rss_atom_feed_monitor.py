"""RSS 2.0 and Atom XML syndication feed polling monitor and publication notifier."""

from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    sanitize_url_and_ips,
    validate_external_http_url,
)

_UNSAFE_XML_DECL_RE = re.compile(r"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def _parse_feed(xml_text: str) -> Dict[str, Any]:
    """Parse RSS or Atom XML string and extract feed channel and item entries."""
    if _UNSAFE_XML_DECL_RE.search(xml_text):
        raise ValueError("Unsafe XML DOCTYPE/ENTITY declaration rejected.")
    # Remove XML namespaces to simplify ElementTree tag lookups
    cleaned = re.sub(r' xmlns(:[a-zA-Z0-9_-]+)?="[^"]+"', "", xml_text)
    root = ET.fromstring(cleaned)

    feed_type = "rss"
    items: List[Dict[str, str]] = []
    feed_title = ""

    if "feed" in root.tag.lower():
        # Atom feed
        feed_type = "atom"
        feed_title = root.findtext("title") or "Untitled Feed"
        for entry in root.findall(".//entry"):
            title = entry.findtext("title") or ""
            link = ""
            link_el = entry.find("link")
            if link_el is not None:
                link = link_el.get("href") or link_el.text or ""
            published = entry.findtext("published") or entry.findtext("updated") or ""
            summary = entry.findtext("summary") or entry.findtext("content") or ""
            items.append({
                "title": sanitize_url_and_ips(title.strip()),
                "link": sanitize_url_and_ips(link.strip()),
                "published": published.strip(),
                "summary": sanitize_url_and_ips(summary.strip()),
            })
    else:
        # RSS feed
        channel = root.find(".//channel")
        if channel is not None:
            feed_title = channel.findtext("title") or "Untitled Feed"
            for itm in channel.findall("item"):
                title = itm.findtext("title") or ""
                link = itm.findtext("link") or ""
                pubDate = itm.findtext("pubDate") or ""
                desc = itm.findtext("description") or ""
                items.append({
                    "title": sanitize_url_and_ips(title.strip()),
                    "link": sanitize_url_and_ips(link.strip()),
                    "published": pubDate.strip(),
                    "summary": sanitize_url_and_ips(desc.strip()),
                })

    return {
        "feed_type": feed_type,
        "feed_title": feed_title,
        "item_count": len(items),
        "items": items,
    }


def execute_rss_atom_feed_monitor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    max_items: Optional[int] = None,
) -> Dict[str, Any]:
    """Poll RSS/Atom feed and extract latest published articles.

    Args:
        target: Target URL or XML file path.
        is_file: Treat target as local file path.
        output_path: Optional path to save parsed JSON alert list.
        max_items: Cap on the number of latest items returned.

    Returns:
        Structured feed payload dictionary.
    """
    if is_file or os.path.isfile(target):
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Feed file not found: {target}")
        with open(target, mode="r", encoding="utf-8", errors="replace") as f:
            xml_text = f.read()
    else:
        import urllib.request
        safe_url = validate_external_http_url(target)
        req = urllib.request.Request(
            safe_url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        )
        tls_ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=15, context=tls_ctx) as resp:
            xml_text = resp.read().decode("utf-8", errors="replace")

    feed_data = _parse_feed(xml_text)
    feed_data["feed_title"] = sanitize_url_and_ips(str(feed_data.get("feed_title", "")))
    if max_items and len(feed_data["items"]) > max_items:
        feed_data["items"] = feed_data["items"][:max_items]
        feed_data["item_count"] = len(feed_data["items"])

    result = {
        "status": "success",
        "target": sanitize_url_and_ips(target),
        "feed": feed_data,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="RSS 2.0 and Atom XML syndication feed polling monitor and publication notifier."
    )
    parser.add_argument("--target", "-t", required=True, help="Web feed URL or local XML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--max-items", "-m", type=int, help="Limit number of items returned")
    parser.add_argument("--output", "-o", help="Path to write JSON alert output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_rss_atom_feed_monitor(
            target=args.target,
            is_file=args.file,
            max_items=args.max_items,
            output_path=args.output,
        )
        feed = res["feed"]
        print(f"Polled {feed['feed_type'].upper()} feed '{feed['feed_title']}': {feed['item_count']} items found")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
