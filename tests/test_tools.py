"""Unit tests for all 10 web scraping and lead intelligence tools."""

import json
import os
import sys
import tempfile
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from web_scraping_lead_intel.tools.lead_contact_extractor import execute_lead_contact_extractor
from web_scraping_lead_intel.tools.meta_seo_auditor import execute_meta_seo_auditor
from web_scraping_lead_intel.tools.sitemap_robots_spider import execute_sitemap_robots_spider
from web_scraping_lead_intel.tools.broken_link_checker import execute_broken_link_checker
from web_scraping_lead_intel.tools.schema_org_microdata_extractor import execute_schema_org_microdata_extractor
from web_scraping_lead_intel.tools.dom_content_scraper import execute_dom_content_scraper
from web_scraping_lead_intel.tools.headless_page_snapshotter import execute_headless_page_snapshotter
from web_scraping_lead_intel.tools.rss_atom_feed_monitor import execute_rss_atom_feed_monitor
from web_scraping_lead_intel.tools.social_profile_finder import execute_social_profile_finder
from web_scraping_lead_intel.tools.batch_asset_downloader import execute_batch_asset_downloader


SAMPLE_HTML = """<!DOCTYPE html>
<html>
<head>
  <title>Engineering Blog - Production Architecture</title>
  <meta name="description" content="Technical deep dives into high-throughput backend systems and distributed networking.">
  <link rel="canonical" href="https://example.com/blog/systems">
  <meta property="og:title" content="Engineering Blog">
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "TechArticle", "headline": "High-Throughput Systems"}
  </script>
</head>
<body>
  <header>
    <h1>Distributed Systems Architecture</h1>
  </header>
  <main class="content">
    <p>For inquiries, contact us at contact@enterprise.com or call +1-800-555-0199.</p>
    <a href="https://linkedin.com/company/enterprise-tech">LinkedIn</a>
    <a href="https://github.com/enterprise-org">GitHub</a>
    <a href="https://twitter.com/enterprisetech">Twitter</a>
    <a href="#section1">Internal Anchor</a>
    <img src="/img/arch.png" alt="Architecture diagram">
  </main>
</body>
</html>"""


def test_tool_01_lead_contact_extractor(tmp_path):
    html_file = tmp_path / "page.html"
    html_file.write_text(SAMPLE_HTML, encoding="utf-8")

    res = execute_lead_contact_extractor(target=str(html_file), is_file=True)
    assert res["status"] == "success"
    assert "contact@enterprise.com" in res["data"]["emails"]
    assert "linkedin" in res["data"]["social_profiles"]


def test_tool_02_meta_seo_auditor(tmp_path):
    html_file = tmp_path / "page.html"
    html_file.write_text(SAMPLE_HTML, encoding="utf-8")

    res = execute_meta_seo_auditor(target=str(html_file), is_file=True)
    assert res["status"] == "success"
    audit = res["audit"]
    assert audit["title"] == "Engineering Blog - Production Architecture"
    assert audit["h1_count"] == 1
    assert audit["score"] >= 80


def test_tool_03_sitemap_robots_spider(tmp_path):
    # Test robots.txt parsing
    robots = tmp_path / "robots.txt"
    robots.write_text("User-agent: *\nDisallow: /admin/\nAllow: /public/\nSitemap: https://example.com/sitemap.xml\n", encoding="utf-8")

    res = execute_sitemap_robots_spider(target=str(robots), is_file=True)
    assert res["status"] == "success"
    assert res["type"] == "robots_txt"
    assert "https://example.com/sitemap.xml" in res["sitemaps"]

    # Test sitemap XML parsing
    sitemap = tmp_path / "sitemap.xml"
    sitemap.write_text("""<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://example.com/page1</loc><priority>0.8</priority></url>
      <url><loc>https://example.com/page2</loc><priority>0.5</priority></url>
    </urlset>""", encoding="utf-8")

    res_sm = execute_sitemap_robots_spider(target=str(sitemap), is_file=True, is_sitemap=True)
    assert res_sm["status"] == "success"
    assert res_sm["urls_count"] == 2


def test_tool_04_broken_link_checker():
    # Pass simulated link list
    simulated_links = ["http://127.0.0.1:9999/non_existent_dead_link"]
    res = execute_broken_link_checker(
        target="http://example.com",
        link_list=simulated_links,
        timeout=1,
    )
    assert res["status"] == "success"
    assert res["total_links_checked"] == 1
    assert res["broken_count"] == 1


def test_tool_05_schema_microdata_extractor(tmp_path):
    html_file = tmp_path / "page.html"
    html_file.write_text(SAMPLE_HTML, encoding="utf-8")

    res = execute_schema_org_microdata_extractor(target=str(html_file), is_file=True)
    assert res["status"] == "success"
    schemas = res["data"]["json_ld_schemas"]
    assert len(schemas) == 1
    assert schemas[0]["@type"] == "TechArticle"


def test_tool_06_dom_content_scraper(tmp_path):
    html_file = tmp_path / "page.html"
    html_file.write_text(SAMPLE_HTML, encoding="utf-8")

    res = execute_dom_content_scraper(
        target=str(html_file),
        selector="header h1",
        is_file=True,
    )
    assert res["status"] == "success"
    assert res["matches_count"] == 1
    assert "Distributed Systems Architecture" in res["matches"][0]


def test_tool_07_headless_snapshotter(tmp_path):
    html_file = tmp_path / "source.html"
    html_file.write_text("<html><body>Snapshot Test</body></html>", encoding="utf-8")
    out_snap = tmp_path / "snapshot.html"

    # Read from local file path formatted as file URI
    file_uri = html_file.resolve().as_uri()
    res = execute_headless_page_snapshotter(
        target=file_uri,
        output_html_path=str(out_snap),
    )
    assert res["status"] == "success"
    assert os.path.isfile(str(out_snap))


def test_tool_08_feed_monitor(tmp_path):
    rss_file = tmp_path / "feed.xml"
    rss_file.write_text("""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Tech Dispatch</title>
        <link>https://example.com</link>
        <item>
          <title>Release 1.0 Available</title>
          <link>https://example.com/posts/1</link>
          <pubDate>Mon, 10 Nov 2026 12:00:00 GMT</pubDate>
          <description>New version deployed.</description>
        </item>
      </channel>
    </rss>""", encoding="utf-8")

    res = execute_rss_atom_feed_monitor(target=str(rss_file), is_file=True)
    assert res["status"] == "success"
    feed = res["feed"]
    assert feed["feed_title"] == "Tech Dispatch"
    assert feed["item_count"] == 1
    assert feed["items"][0]["title"] == "Release 1.0 Available"


def test_tool_09_social_profile_finder(tmp_path):
    html_file = tmp_path / "page.html"
    html_file.write_text(SAMPLE_HTML, encoding="utf-8")

    res = execute_social_profile_finder(target=str(html_file), is_file=True)
    assert res["status"] == "success"
    assert res["platforms_detected"] >= 2
    assert "github" in res["profiles"]


def test_tool_10_batch_asset_downloader(tmp_path):
    src_file = tmp_path / "asset.txt"
    src_file.write_text("sample binary payload asset", encoding="utf-8")
    dest_dir = tmp_path / "downloads"

    file_uri = src_file.resolve().as_uri()
    res = execute_batch_asset_downloader(
        urls=[file_uri],
        destination_dir=str(dest_dir),
    )
    assert res["status"] == "success"
    assert res["successful_downloads"] == 1
