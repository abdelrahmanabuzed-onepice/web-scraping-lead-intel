import sys
from pathlib import Path
_s = str(Path(__file__).resolve().parent.parent)
if _s not in sys.path:
    sys.path.insert(0, _s)

"""Unified Command Line Interface dispatcher for Web Scraping and Lead Intel tools."""

import argparse
import sys
from typing import List, Optional

from web_scraping_lead_intel.tools.lead_contact_extractor import build_parser as parse_contact, main as main_contact
from web_scraping_lead_intel.tools.meta_seo_auditor import build_parser as parse_seo, main as main_seo
from web_scraping_lead_intel.tools.sitemap_robots_spider import build_parser as parse_spider, main as main_spider
from web_scraping_lead_intel.tools.broken_link_checker import build_parser as parse_links, main as main_links
from web_scraping_lead_intel.tools.schema_org_microdata_extractor import build_parser as parse_schema, main as main_schema
from web_scraping_lead_intel.tools.dom_content_scraper import build_parser as parse_dom, main as main_dom
from web_scraping_lead_intel.tools.headless_page_snapshotter import build_parser as parse_snap, main as main_snap
from web_scraping_lead_intel.tools.rss_atom_feed_monitor import build_parser as parse_feed, main as main_feed
from web_scraping_lead_intel.tools.social_profile_finder import build_parser as parse_social, main as main_social
from web_scraping_lead_intel.tools.batch_asset_downloader import build_parser as parse_down, main as main_down


def build_parser() -> argparse.ArgumentParser:
    """Build unified multi-command argument parser."""
    parser = argparse.ArgumentParser(
        prog="leadintel-cli",
        description="Web Scraping and Lead Intelligence CLI suite.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available lead intelligence subcommands")

    subparsers.add_parser("contact-extract", parents=[parse_contact()], add_help=False, help="Extract business emails and phone numbers")
    subparsers.add_parser("seo-audit", parents=[parse_seo()], add_help=False, help="Audit on-page SEO tags and calculate health score")
    subparsers.add_parser("spider", parents=[parse_spider()], add_help=False, help="Parse robots.txt and XML sitemap routes")
    subparsers.add_parser("check-links", parents=[parse_links()], add_help=False, help="Detect dead links and 404 responses")
    subparsers.add_parser("schema-extract", parents=[parse_schema()], add_help=False, help="Extract JSON-LD and Microdata entities")
    subparsers.add_parser("scrape-dom", parents=[parse_dom()], add_help=False, help="Scrape elements via CSS selectors")
    subparsers.add_parser("snapshot", parents=[parse_snap()], add_help=False, help="Capture rendered DOM snapshots")
    subparsers.add_parser("monitor-feed", parents=[parse_feed()], add_help=False, help="Poll RSS and Atom syndication feeds")
    subparsers.add_parser("find-social", parents=[parse_social()], add_help=False, help="Discover brand social media profiles")
    subparsers.add_parser("download-assets", parents=[parse_down()], add_help=False, help="Batch download assets with SHA-256 checks")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Unified CLI dispatch routine."""
    if argv is None:
        argv = sys.argv[1:]

    parser = build_parser()
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0

    command_map = {
        "contact-extract": main_contact,
        "seo-audit": main_seo,
        "spider": main_spider,
        "check-links": main_links,
        "schema-extract": main_schema,
        "scrape-dom": main_dom,
        "snapshot": main_snap,
        "monitor-feed": main_feed,
        "find-social": main_social,
        "download-assets": main_down,
    }

    subcommand = argv[0]
    if subcommand in command_map:
        return command_map[subcommand](argv[1:])

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
