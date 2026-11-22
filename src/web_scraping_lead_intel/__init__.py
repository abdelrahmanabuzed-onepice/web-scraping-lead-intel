"""Web Scraping & Lead Intelligence Arsenal.

Production-grade web crawlers, contact scrapers, SEO metadata auditors,
broken link verifiers, and structured entity parsers.
"""

__version__ = "1.0.0"
__author__ = "Abdelrahman Abouzed"

from web_scraping_lead_intel.tools import (
    execute_lead_contact_extractor,
    execute_meta_seo_auditor,
    execute_sitemap_robots_spider,
    execute_broken_link_checker,
    execute_schema_org_microdata_extractor,
    execute_dom_content_scraper,
    execute_headless_page_snapshotter,
    execute_rss_atom_feed_monitor,
    execute_social_profile_finder,
    execute_batch_asset_downloader,
)

__all__ = [
    "__version__",
    "__author__",
    "execute_lead_contact_extractor",
    "execute_meta_seo_auditor",
    "execute_sitemap_robots_spider",
    "execute_broken_link_checker",
    "execute_schema_org_microdata_extractor",
    "execute_dom_content_scraper",
    "execute_headless_page_snapshotter",
    "execute_rss_atom_feed_monitor",
    "execute_social_profile_finder",
    "execute_batch_asset_downloader",
]
