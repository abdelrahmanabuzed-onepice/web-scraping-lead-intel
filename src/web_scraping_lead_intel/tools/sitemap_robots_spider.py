"""Robots.txt rule parser and XML sitemap URL enumeration spider."""

import argparse
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional


def _parse_robots_txt(content: str) -> Dict[str, Any]:
    """Parse robots.txt rules and extract Disallow, Allow, Crawl-delay, and Sitemaps."""
    user_agents: Dict[str, Dict[str, List[str]]] = {}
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
            if current_agent not in user_agents:
                user_agents[current_agent] = {"disallow": [], "allow": []}
        elif key == "disallow":
            if current_agent not in user_agents:
                user_agents[current_agent] = {"disallow": [], "allow": []}
            if val:
                user_agents[current_agent]["disallow"].append(val)
        elif key == "allow":
            if current_agent not in user_agents:
                user_agents[current_agent] = {"disallow": [], "allow": []}
            if val:
                user_agents[current_agent]["allow"].append(val)
        elif key == "sitemap":
            sitemaps.append(val)

    return {
        "user_agents": user_agents,
        "sitemaps": list(set(sitemaps)),
    }


def _parse_sitemap_xml(xml_content: str) -> List[Dict[str, str]]:
    """Parse sitemap XML and extract URL locations, lastmod, and priority."""
    urls = []
    # Strip default XML namespaces for simpler ElementTree querying
    xml_cleaned = re.sub(r' xmlns="[^"]+"', "", xml_content, count=1)
    try:
        root = ET.fromstring(xml_cleaned)
        # Check if sitemapindex or urlset
        if root.tag.endswith("sitemapindex"):
            for sm in root.findall(".//sitemap"):
                loc = sm.findtext("loc")
                if loc:
                    urls.append({"loc": loc.strip(), "type": "sitemap_index"})
        else:
            for u in root.findall(".//url"):
                loc = u.findtext("loc")
                lastmod = u.findtext("lastmod") or ""
                priority = u.findtext("priority") or ""
                if loc:
                    urls.append({
                        "loc": loc.strip(),
                        "lastmod": lastmod.strip(),
                        "priority": priority.strip(),
                        "type": "url",
                    })
    except Exception:
        # Fallback regex extraction if XML malformed
        for match in re.finditer(r"<loc>(.*?)</loc>", xml_content, flags=re.IGNORECASE):
            urls.append({"loc": match.group(1).strip(), "type": "url"})

    return urls


def execute_sitemap_robots_spider(
    target: str,
    is_file: bool = False,
    is_sitemap: bool = False,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Inspect robots.txt or parse sitemap XML to discover crawlable routes.

    Args:
        target: Target URL or local file path.
        is_file: Treat target as local file path.
        is_sitemap: Explicitly treat input content as XML sitemap rather than robots.txt.
        output_path: Optional destination to write JSON discovery report.

    Returns:
        Structured dictionary listing rules and indexed URLs.
    """
    if is_file or os.path.isfile(target):
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Local file not found: {target}")
        with open(target, mode="r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    else:
        import urllib.request
        req = urllib.request.Request(
            target,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8", errors="replace")

    # Determine if sitemap or robots
    looks_like_xml = "<urlset" in content.lower() or "<sitemapindex" in content.lower() or is_sitemap

    if looks_like_xml:
        sitemap_urls = _parse_sitemap_xml(content)
        result = {
            "status": "success",
            "target": target,
            "type": "sitemap_xml",
            "urls_count": len(sitemap_urls),
            "urls": sitemap_urls,
        }
    else:
        robots_info = _parse_robots_txt(content)
        result = {
            "status": "success",
            "target": target,
            "type": "robots_txt",
            "rules": robots_info["user_agents"],
            "sitemaps": robots_info["sitemaps"],
        }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Robots.txt rule parser and XML sitemap URL enumeration spider."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--sitemap", action="store_true", help="Treat target explicitly as an XML sitemap")
    parser.add_argument("--output", "-o", help="Path to write JSON discovery output")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_sitemap_robots_spider(
            target=args.target,
            is_file=args.file,
            is_sitemap=args.sitemap,
            output_path=args.output,
        )
        if res["type"] == "sitemap_xml":
            print(f"Extracted {res['urls_count']} URLs from XML sitemap")
        else:
            print(f"Parsed robots.txt: {len(res['rules'])} agent rules, {len(res['sitemaps'])} sitemaps detected")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
