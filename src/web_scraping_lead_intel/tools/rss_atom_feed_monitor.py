"""RSS 2.0 and Atom XML syndication feed polling monitor and publication notifier."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    atomic_write_text,
    read_safe_local_bytes,
    safe_fetch_bytes,
    sanitize_url_and_ips,
    validate_external_http_url,
    validate_safe_output_path,
)

_UNSAFE_XML_DECL_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY|ELEMENT|ATTLIST|NOTATION)\b", re.IGNORECASE)


def _parse_feed(xml_text: str) -> Dict[str, Any]:
    """Parse RSS or Atom XML string safely across default and prefixed XML namespaces."""
    if not isinstance(xml_text, str) or "\x00" in xml_text:
        raise ValueError("Unsafe NUL byte in XML feed rejected.")
    if _UNSAFE_XML_DECL_RE.search(xml_text):
        raise ValueError("Unsafe XML DOCTYPE/ENTITY declaration rejected.")
    cleaned = xml_text.lstrip("\ufeff").strip()
    try:
        try:
            import defusedxml.ElementTree as DET  # type: ignore

            root = DET.fromstring(cleaned)
        except ImportError:
            root = ET.fromstring(cleaned)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed XML feed: {exc}") from exc

    # Strip Clark {namespace} URIs in-place so prefixed feeds (<atom:feed>, <dc:creator>) resolve cleanly
    for elem in root.iter():
        if isinstance(elem.tag, str) and elem.tag.startswith("{") and "}" in elem.tag:
            elem.tag = elem.tag.rsplit("}", 1)[1]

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
        "feed_title": sanitize_url_and_ips(feed_title),
        "item_count": len(items),
        "items": items,
    }


def execute_rss_atom_feed_monitor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    max_items: Optional[int] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Poll RSS/Atom feed and extract latest published articles."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if max_items is not None and (isinstance(max_items, bool) or not isinstance(max_items, int) or max_items < 1):
        raise ValueError("max_items must be a positive integer.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")

    if is_file or os.path.isfile(target):
        xml_text = read_safe_local_bytes(target, label="feed file").decode("utf-8-sig", errors="replace").lstrip("\ufeff")
    else:
        safe_url = validate_external_http_url(target, allow_internal=allow_internal)
        xml_text = safe_fetch_bytes(
            safe_url,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        ).decode("utf-8-sig", errors="replace").lstrip("\ufeff")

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
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
