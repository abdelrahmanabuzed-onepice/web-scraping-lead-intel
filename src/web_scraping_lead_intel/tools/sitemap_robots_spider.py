"""Robots.txt rule parser and XML sitemap URL enumeration spider."""

from __future__ import annotations

import argparse
import json
import logging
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

logger = logging.getLogger(__name__)


def _parse_robots_txt(content: str) -> Dict[str, Any]:
    """Parse robots.txt rules and extract Disallow, Allow, Crawl-delay, and Sitemaps."""
    user_agents: Dict[str, Dict[str, Any]] = {}
    sitemaps: List[str] = []
    current_agent = "*"

    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue

        key, val = line.split(":", 1)
        key = key.strip().lower()
        val = val.strip()

        if key == "user-agent":
            current_agent = val.lower()
            user_agents.setdefault(current_agent, {"disallow": [], "allow": [], "crawl_delay": None})
        elif key == "disallow":
            user_agents.setdefault(current_agent, {"disallow": [], "allow": [], "crawl_delay": None})
            if val:
                user_agents[current_agent]["disallow"].append(val)
        elif key == "allow":
            user_agents.setdefault(current_agent, {"disallow": [], "allow": [], "crawl_delay": None})
            if val:
                user_agents[current_agent]["allow"].append(val)
        elif key == "crawl-delay":
            user_agents.setdefault(current_agent, {"disallow": [], "allow": [], "crawl_delay": None})
            try:
                user_agents[current_agent]["crawl_delay"] = float(val)
            except ValueError:
                user_agents[current_agent]["crawl_delay"] = val
        elif key == "sitemap":
            sitemaps.append(sanitize_url_and_ips(val))

    return {
        "user_agents": user_agents,
        "sitemaps": sorted(set(sitemaps)),
    }


def _parse_sitemap_xml(xml_content: str) -> List[Dict[str, str]]:
    """Parse sitemap XML safely (blocking XXE/DTD) and extract URL locations."""
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY|ELEMENT|ATTLIST|NOTATION)\b", xml_content, flags=re.IGNORECASE):
        raise ValueError("Unsafe XML sitemap blocked: <!DOCTYPE / <!ENTITY declarations are not allowed.")

    urls: List[Dict[str, str]] = []
    try:
        root = ET.fromstring(xml_content.strip())
        if root.tag.endswith("sitemapindex"):
            for sm in root.findall(".//{*}sitemap"):
                loc = sm.findtext("{*}loc")
                if loc:
                    urls.append({"loc": sanitize_url_and_ips(loc.strip()), "type": "sitemap_index"})
        else:
            for u in root.findall(".//{*}url"):
                loc = u.findtext("{*}loc")
                lastmod = u.findtext("{*}lastmod") or ""
                priority = u.findtext("{*}priority") or ""
                if loc:
                    urls.append({
                        "loc": sanitize_url_and_ips(loc.strip()),
                        "lastmod": lastmod.strip(),
                        "priority": priority.strip(),
                        "type": "url",
                    })
    except ET.ParseError as exc:
        logger.debug("Malformed sitemap XML, falling back to tag extraction: %s", exc)
        for match in re.finditer(r"<loc>(.*?)</loc>", xml_content, flags=re.IGNORECASE):
            urls.append({"loc": sanitize_url_and_ips(match.group(1).strip()), "type": "url"})

    return urls


def execute_sitemap_robots_spider(
    target: str,
    is_file: bool = False,
    is_sitemap: bool = False,
    output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Inspect robots.txt or parse sitemap XML safely to discover crawlable routes."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")
    if is_file or os.path.isfile(target):
        content = read_safe_local_bytes(target, label="local file").decode("utf-8-sig", errors="replace").lstrip("\ufeff")
        safe_target = sanitize_url_and_ips(target)
    else:
        validated_url = validate_external_http_url(target, allow_internal=allow_internal)
        content = safe_fetch_bytes(
            validated_url,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        ).decode("utf-8-sig", errors="replace").lstrip("\ufeff")
        safe_target = sanitize_url_and_ips(validated_url)

    looks_like_xml = "<urlset" in content.lower() or "<sitemapindex" in content.lower() or is_sitemap

    if looks_like_xml:
        sitemap_urls = _parse_sitemap_xml(content)
        result: Dict[str, Any] = {
            "status": "success",
            "target": safe_target,
            "type": "sitemap_xml",
            "urls_count": len(sitemap_urls),
            "urls": sitemap_urls,
        }
    else:
        robots_info = _parse_robots_txt(content)
        result = {
            "status": "success",
            "target": safe_target,
            "type": "robots_txt",
            "rules": robots_info["user_agents"],
            "sitemaps": robots_info["sitemaps"],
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
        description="Robots.txt rule parser and XML sitemap URL enumeration spider."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--sitemap", action="store_true", help="Treat target explicitly as an XML sitemap")
    parser.add_argument("--allow-internal", action="store_true", help="Allow scanning localhost/private targets.")
    parser.add_argument("--output", "-o", help="Path to write JSON discovery output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point for standalone execution."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_sitemap_robots_spider(
            target=args.target,
            is_file=args.file,
            is_sitemap=args.sitemap,
            output_path=args.output,
            allow_internal=args.allow_internal,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
