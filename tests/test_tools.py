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


def test_lead_extractor_mailto_classification_noreply_and_csv_safety(tmp_path):
    from web_scraping_lead_intel.tools._privacy import csv_safe_cell

    lead_html = """<!DOCTYPE html>
    <html><body>
      <a href="mailto:Abdelrahman.Lead@acme.example?subject=Hi">Email Lead</a>
      <p>Sales: sales&#64;acme.example | Automated: noreply@acme.example</p>
    </body></html>"""
    html_file = tmp_path / "leads.html"
    html_file.write_text(lead_html, encoding="utf-8")
    csv_out = tmp_path / "leads.csv"

    res = execute_lead_contact_extractor(target=str(html_file), is_file=True, csv_output_path=str(csv_out))
    assert res["personal_email_count"] == 1
    assert res["role_email_count"] == 1
    assert "abdelrahman.lead@acme.example" in res["data"]["personal_emails"]
    assert "sales@acme.example" in res["data"]["role_emails"]
    assert "noreply@acme.example" in res["data"]["ignored_noreply"]
    assert "noreply@acme.example" not in res["data"]["emails"]
    assert csv_out.is_file()
    raw_bytes = csv_out.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf")  # UTF-8-SIG for Excel
    assert csv_safe_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"


def test_batch_asset_downloader_path_traversal_and_scheme_block(tmp_path):
    dest_dir = tmp_path / "dl"
    res = execute_batch_asset_downloader(
        urls=[
            "javascript:alert(1)",
            "http://u:secret@203.0.113.55/%2e%2e%5cescape.txt",
        ],
        destination_dir=str(dest_dir),
        timeout=1,
    )
    assert res["status"] == "partial_failure"
    assert res["failed_downloads"] == 2
    assert not (tmp_path / "escape.txt").exists()
    http_entry = next(r for r in res["results"] if "REDACTED-IP" in r["url"])
    assert "[REDACTED-SECRET]" in http_entry["url"]
    assert "secret" not in http_entry["url"]
    assert http_entry["filename"] != "../escape.txt"


def test_privacy_ipv6_ssrf_guard_and_csv_formula_hygiene():
    import pytest
    from web_scraping_lead_intel.tools._privacy import (
        csv_safe_cell,
        is_local_ip,
        sanitize_url_and_ips,
        validate_external_http_url,
    )

    assert is_local_ip("::1") is True
    assert is_local_ip("::ffff:127.0.0.1") is True
    assert is_local_ip("::ffff:203.0.113.5") is False
    assert is_local_ip("2001:4860:4860::8888") is False

    raw = (
        "10:12:45 src=https://tok:pw@203.0.113.9/a "
        "v6=2001:db8::5 mapped=::ffff:198.51.100.2 local=127.0.0.1/::1 "
        r"path=C:\Users\nuns\file C:\Users\Public\ok token=sk-test-abcdef1234567890"
    )
    once = sanitize_url_and_ips(raw)
    assert once == sanitize_url_and_ips(once)
    assert "10:12:45" in once
    assert "203.0.113.9" not in once
    assert "2001:db8::5" not in once
    assert "198.51.100.2" not in once
    assert "sk-test-abcdef1234567890" not in once
    assert "C:\\Users\\[REDACTED-USER]" in once
    assert "C:\\Users\\Public\\ok" in once
    assert "127.0.0.1" in once

    assert csv_safe_cell(" =CMD|calc\r\nline2") == "' =CMD|calc\nline2"

    for bad_url in (
        "file:///C:/Windows/win.ini",
        "http://127.0.0.1:8080/admin",
        "http://169.254.169.254/latest/meta-data/",
        "https://example.com/\r\nX-Injected: 1",
        "https://example.com/%0d%0aX-Injected: 1",
    ):
        with pytest.raises(ValueError):
            validate_external_http_url(bad_url)
    assert validate_external_http_url("http://127.0.0.1:8080/ok", allow_internal=True).startswith("http://127.0.0.1")


def test_meta_seo_deep_jsonld_heading_skip_and_ssrf_block(tmp_path):
    import pytest

    rich_html = tmp_path / "seo.html"
    rich_html.write_text(
        """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <title>أداة تدقيق السيو والأمن السيبراني الاحترافية</title>
  <meta name="description" content="وصف تعريفي كامل باللغة العربية لتحسين ترتيب البحث وضمان البنية الدلالية.">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="index, follow, noindex">
  <link rel="canonical" href="https://example.com/ar/seo">
  <meta property="og:title" content="أداة تدقيق السيو">
  <script type="application/ld+json">{"@graph": [{"@type": "Person"}, {"@type": "SoftwareApplication"}]}</script>
  <script type="application/ld+json">{broken json</script>
</head>
<body>
  <h1>العنوان الرئيسي</h1>
  <h3>عنوان فرعي يتخطى h2</h3>
  <a href="https://ext.example" target="_blank">External Link</a>
</body>
</html>""",
        encoding="utf-8",
    )
    res = execute_meta_seo_auditor(target=str(rich_html), is_file=True)
    audit = res["audit"]
    assert audit["html_lang"] == "ar"
    assert audit["html_dir"] == "rtl"
    assert audit["viewport_present"] is True
    assert audit["json_ld_types"] == ["Person", "SoftwareApplication"]
    assert audit["json_ld_invalid_count"] == 1
    assert audit["heading_skips"] == ["h1->h3"]
    assert audit["unsafe_blank_links"] == 1
    assert any("noindex" in i for i in audit["issues"])

    with pytest.raises(ValueError, match="SSRF"):
        execute_meta_seo_auditor(target="http://169.254.169.254/latest/meta-data/", is_file=False)


def test_sitemap_xxe_block_and_robots_crawl_delay(tmp_path):
    import pytest

    xxe_sitemap = tmp_path / "xxe.xml"
    xxe_sitemap.write_text(
        '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///C:/Windows/win.ini">]><urlset><url><loc>&xxe;</loc></url></urlset>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unsafe XML"):
        execute_sitemap_robots_spider(target=str(xxe_sitemap), is_file=True, is_sitemap=True)

    robots = tmp_path / "robots_delay.txt"
    robots.write_text(
        "User-agent: Googlebot\nCrawl-delay: 2.5\nDisallow: /private/\nSitemap: https://u:pw@203.0.113.8/sitemap.xml\n",
        encoding="utf-8",
    )
    res = execute_sitemap_robots_spider(target=str(robots), is_file=True)
    assert res["rules"]["googlebot"]["crawl_delay"] == 2.5
    assert "203.0.113.8" not in res["sitemaps"][0]
    assert "[REDACTED-IP]" in res["sitemaps"][0]
    assert "pw" not in res["sitemaps"][0]


def test_privacy_forward_slash_paths_idempotency_and_cloud_metadata_ssrf():
    import pytest
    from web_scraping_lead_intel.tools._privacy import (
        sanitize_url_and_ips,
        validate_external_http_url,
    )

    raw = "C:/Users/alice/logs Proxy-Authorization: Basic dXNlcjpwYXNz Basic metadata"
    sanitized = sanitize_url_and_ips(raw)
    assert "alice" not in sanitized
    assert "[REDACTED-USER]" in sanitized
    assert "dXNlcjpwYXNz" not in sanitized
    assert "[REDACTED-SECRET]" in sanitized
    assert "Basic metadata" in sanitized
    assert sanitize_url_and_ips(sanitized) == sanitized
    assert "Public" in sanitize_url_and_ips("C:/Users/Public/readme.md")

    for bad_url in (
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://metadata.google.internal./latest",
        "http://metadata.goog/",
        "http://instance-data/",
        "http://100.100.100.200/latest/",
        "http://169.254.169.254/latest/",
    ):
        with pytest.raises(ValueError):
            validate_external_http_url(bad_url)


def test_rss_feed_xxe_ssrf_and_output_redaction(tmp_path):
    import pytest
    from web_scraping_lead_intel.tools.rss_atom_feed_monitor import (
        execute_rss_atom_feed_monitor,
    )

    xxe_file = tmp_path / "xxe.xml"
    xxe_file.write_text(
        '<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        "<rss><channel><title>X</title></channel></rss>",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="DOCTYPE|ENTITY"):
        execute_rss_atom_feed_monitor(target=str(xxe_file), is_file=True)

    for ssrf_url in (
        "http://metadata.google.internal/rss.xml",
        "http://100.100.100.200/feed.xml",
        "http://127.0.0.1/feed.xml",
    ):
        with pytest.raises(ValueError, match="Blocked"):
            execute_rss_atom_feed_monitor(target=ssrf_url, is_file=False)

    rss_file = tmp_path / "safe.xml"
    rss_file.write_text(
        "<rss version='2.0'><channel>"
        "<title>Feed C:/Users/bob/feed</title>"
        "<item>"
        "<title>Bearer token_secret_99887766</title>"
        "<link>https://203.0.113.10/news</link>"
        "<pubDate>Mon, 01 Jan 2026 00:00:00 GMT</pubDate>"
        "<description>Alert on 203.0.113.10 for C:/Users/bob/report.txt</description>"
        "</item></channel></rss>",
        encoding="utf-8",
    )
    feed_res = execute_rss_atom_feed_monitor(target=str(rss_file), is_file=True)
    assert feed_res["status"] == "success"
    assert "[REDACTED-USER]" in feed_res["feed"]["feed_title"]
    item = feed_res["feed"]["items"][0]
    assert "token_secret_99887766" not in item["title"]
    assert "[REDACTED-SECRET]" in item["title"]
    assert "203.0.113.10" not in item["link"]
    assert "[REDACTED-IP]" in item["link"]
    assert "bob" not in item["summary"]


def test_batch_asset_downloader_ssrf_and_crlf_block_keeps_file_uri(tmp_path):
    from web_scraping_lead_intel.tools.batch_asset_downloader import (
        execute_batch_asset_downloader,
    )

    src_file = tmp_path / "valid_asset.txt"
    src_file.write_text("hello-lead-intel", encoding="utf-8")
    dest_dir = tmp_path / "downloads"

    res = execute_batch_asset_downloader(
        urls=[
            src_file.resolve().as_uri(),
            "http://metadata.google.internal/secret.txt",
            "http://169.254.169.254/latest/meta-data/",
            "https://example.com/a\rb.txt",
        ],
        destination_dir=str(dest_dir),
    )
    assert res["status"] == "partial_failure"
    assert res["successful_downloads"] == 1
    assert res["failed_downloads"] == 3
    assert (dest_dir / "valid_asset.txt").read_text(encoding="utf-8") == "hello-lead-intel"
    errors = [r["error"] for r in res["results"] if r["status"] == "failed"]
    assert any("SSRF" in err for err in errors)
    assert any("control character" in err for err in errors)


def test_privacy_prose_kv_metadata_redirect_and_seo_canonical_mirroring(tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import socket
    import threading
    import pytest
    from web_scraping_lead_intel.tools._privacy import sanitize_url_and_ips, validate_external_http_url

    sample = (
        'X-Goog-Api-Key: goog_9988 Authorization: rawtok444 '
        'password="qSec!" "client_secret": "sec_12345" ghs_serviceToken1234 '
        'Basic docs explain Token bucket limits'
    )
    scrubbed = sanitize_url_and_ips(sample)
    assert sanitize_url_and_ips(scrubbed) == scrubbed
    assert "goog_9988" not in scrubbed
    assert "Authorization: [REDACTED-SECRET]" in scrubbed
    assert "rawtok444" not in scrubbed
    assert 'password="[REDACTED-SECRET]"' in scrubbed
    assert "qSec!" not in scrubbed
    assert '"client_secret": "[REDACTED-SECRET]"' in scrubbed
    assert "sec_12345" not in scrubbed
    assert "ghs_serviceToken1234" not in scrubbed
    assert "Basic docs explain Token bucket limits" in scrubbed

    # Cloud IMDS & wildcard targets stay blocked even when allow_internal=True
    for imds_url in (
        "http://169.254.169.254/latest/meta-data/",
        "http://[fd00:ec2::254]/latest/meta-data/",
        "http://[::ffff:169.254.169.254]/",
        "http://0.0.0.0/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://db.internal/status",
    ):
        with pytest.raises(ValueError, match="SSRF"):
            validate_external_http_url(imds_url, allow_internal=True)

    # 302 redirect to IMDS must be rejected before following
    class _RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    srv = HTTPServer(("127.0.0.1", 0), _RedirectHandler)
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    try:
        with pytest.raises(ValueError, match="SSRF"):
            execute_meta_seo_auditor(target=f"http://127.0.0.1:{srv.server_address[1]}/page", allow_internal=True)
    finally:
        t.join(timeout=2.0)
        srv.server_close()

    # Duplicate canonical & unmirrored JSON-LD name claim
    bad_seo = tmp_path / "dup_canon.html"
    bad_seo.write_text(
        """<!DOCTYPE html><html lang="en"><head>
        <title>Valid Title For Testing SEO Audits</title>
        <meta name="description" content="Complete description text exceeding fifty characters for clean SEO grading.">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <meta property="og:title" content="Test">
        <link rel="canonical" href="https://example.com/a">
        <link rel="canonical" href="https://example.com/b">
        <script type="application/ld+json">{"@type": "Person", "name": "Hidden Entity"}</script>
        </head><body><h1>Main Visible Heading</h1></body></html>""",
        encoding="utf-8",
    )
    res = execute_meta_seo_auditor(target=str(bad_seo), is_file=True)
    assert res["audit"]["canonical_count"] == 2
    assert res["audit"]["json_ld_unmirrored"] == ["Hidden Entity"]
    assert any("Duplicate rel=canonical" in i for i in res["audit"]["issues"])
    assert any("not mirrored visibly" in i for i in res["audit"]["issues"])


def test_schema_dom_downloader_redirect_ssrf_and_linux_home_privacy(tmp_path):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    import pytest
    from web_scraping_lead_intel.tools._privacy import is_local_ip, sanitize_url_and_ips, validate_external_http_url
    from web_scraping_lead_intel.tools.batch_asset_downloader import execute_batch_asset_downloader
    from web_scraping_lead_intel.tools.dom_content_scraper import execute_dom_content_scraper
    from web_scraping_lead_intel.tools.schema_org_microdata_extractor import execute_schema_org_microdata_extractor

    assert is_local_ip("0.0.0.0") is True
    assert is_local_ip("::") is True

    cleaned = sanitize_url_and_ips(
        "bind=http://0.0.0.0:8080/ok path=/home/abdelrahman/leads "
        "refresh_token=rt_8899 secret_key=sk_1122 sk-proj-short123456 AIza1234567890abcdef 203.0.113.5"
    )
    assert cleaned == sanitize_url_and_ips(cleaned)
    assert "http://0.0.0.0:8080/ok" in cleaned
    assert "/home/[REDACTED-USER]/leads" in cleaned
    assert "abdelrahman" not in cleaned
    assert "203.0.113.5" not in cleaned
    for leaked in ("rt_8899", "sk_1122", "sk-proj-short123456", "AIza1234567890abcdef"):
        assert leaked not in cleaned

    for resv in ("https://svc.onion/a", "http://bad.localdomain/", "http://box.home.arpa/"):
        with pytest.raises(ValueError, match="SSRF|Blocked"):
            validate_external_http_url(resv)

    # schema_org and dom_scraper block file:///etc/passwd, metadata IMDS, and 127.0.0.1 by default
    for ssrf_tgt in ("file:///etc/passwd", "http://169.254.169.254/latest/", "http://127.0.0.1:8080/"):
        with pytest.raises(ValueError):
            execute_schema_org_microdata_extractor(target=ssrf_tgt, is_file=False)
        with pytest.raises(ValueError):
            execute_dom_content_scraper(target=ssrf_tgt, selector="h1", is_file=False, delay_seconds=0)

    # Loopback HTTP server returning 302 redirect to cloud IMDS must be rejected by batch_asset_downloader & schema_org
    class _RedirectToIMDS(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    srv = HTTPServer(("127.0.0.1", 0), _RedirectToIMDS)
    t1 = threading.Thread(target=srv.handle_request, daemon=True)
    t1.start()
    try:
        dl = execute_batch_asset_downloader(
            urls=[f"http://127.0.0.1:{srv.server_address[1]}/asset.txt"],
            destination_dir=str(tmp_path / "dl"),
            allow_internal=True,
        )
        assert dl["status"] == "partial_failure"
        assert dl["failed_downloads"] == 1
        assert "SSRF" in dl["results"][0]["error"]
    finally:
        srv.server_close()
        t1.join(timeout=2.0)

    srv2 = HTTPServer(("127.0.0.1", 0), _RedirectToIMDS)
    t2 = threading.Thread(target=srv2.handle_request, daemon=True)
    t2.start()
    try:
        with pytest.raises(Exception, match="SSRF"):
            execute_schema_org_microdata_extractor(
                target=f"http://127.0.0.1:{srv2.server_address[1]}/page",
                is_file=False,
                allow_internal=True,
            )
    finally:
        t2.join(timeout=2.0)
        srv2.server_close()

    # Local Arabic HTML file scrubs user profile from target path cleanly
    ar_html = tmp_path / "C_Users_test.html"
    ar_html.write_text('<html><body><h1>مرحبا</h1><script type="application/ld+json">[{"@type":"Person","name":"عبدالرحمن"},]</script></body></html>', encoding="utf-8")
    dom_ok = execute_dom_content_scraper(target=str(ar_html), selector="h1", is_file=True)
    assert dom_ok["matches"] == ["مرحبا"]
    sch_ok = execute_schema_org_microdata_extractor(target=str(ar_html), is_file=True)
    assert sch_ok["data"]["json_ld_schemas"][0]["name"] == "عبدالرحمن"


def test_cycle_239_privacy_ssrf_and_redaction_across_lead_social_broken_and_snapshot(tmp_path):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    import pytest
    from web_scraping_lead_intel.tools._privacy import (
        csv_safe_cell,
        sanitize_url_and_ips,
    )

    # 1. Privacy fixes: dot-extension IPv4 redaction, 5-octet preservation, private_key, 12-char AQ/SG, ';' & malformed port
    raw = (
        r"[--private-key priv_99] auth=AQ.Abcdef123456 sg=SG.Abcdef123456 f=lead_203.0.113.5.csv "
        r"badport=https://u:pw@203.0.113.9:99999/x oid=1.2.3.4.5 "
        r"PATH=C:\Users\abdelrahman\dl;C:\Users\<USER>\ok;/home/abdelrahman/dl;/home/<USER>/ok"
    )
    cleaned = sanitize_url_and_ips(raw)
    assert sanitize_url_and_ips(cleaned) == cleaned
    for leaked in ("priv_99", "AQ.Abcdef123456", "SG.Abcdef123456", "203.0.113.5", "203.0.113.9", "pw", "abdelrahman"):
        assert leaked not in cleaned
    assert r"--private-key [REDACTED-SECRET]" in cleaned
    assert "[REDACTED-IP].csv" in cleaned
    assert "oid=1.2.3.4.5" in cleaned
    assert r"C:\Users\[REDACTED-USER]\dl;C:\Users\<USER>\ok" in cleaned
    assert "/home/[REDACTED-USER]/dl;/home/<USER>/ok" in cleaned
    assert csv_safe_cell("\v=1+1") == "'\v=1+1"

    # 2. SSRF blocking across lead_contact_extractor, social_profile_finder, broken_link_checker, headless_page_snapshotter
    for ssrf_url in (
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1:8080/internal",
        "file:///etc/passwd",
        "http://svc.onion/",
    ):
        with pytest.raises(ValueError):
            execute_lead_contact_extractor(target=ssrf_url, is_file=False)
        with pytest.raises(ValueError):
            execute_social_profile_finder(target=ssrf_url, is_file=False)
        with pytest.raises(ValueError):
            execute_broken_link_checker(target=ssrf_url, is_file=False)

    for snap_bad in (
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8080/internal",
        "javascript:alert(1)",
        "https://example.com/%0d%0a",
    ):
        with pytest.raises(ValueError):
            execute_headless_page_snapshotter(target=snap_bad, output_html_path=str(tmp_path / "snap.html"))

    # 3. 302 Redirect -> IMDS blocked inside lead_contact_extractor and broken_link_checker
    class _RedirectToIMDS(BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            self.do_HEAD()

        def log_message(self, format: str, *args) -> None:
            return

    srv = HTTPServer(("127.0.0.1", 0), _RedirectToIMDS)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    try:
        with pytest.raises(Exception, match="SSRF"):
            execute_lead_contact_extractor(target=f"http://127.0.0.1:{port}/leads", allow_internal=True)
    finally:
        srv.server_close()
        t.join(timeout=2.0)

    # 4. broken_link_checker blocks metadata links cleanly & clamps max_workers=0
    bl_res = execute_broken_link_checker(
        target="https://example.com/203.0.113.5",
        link_list=["http://169.254.169.254/latest/meta-data/", "file:///etc/passwd"],
        max_workers=0,
        timeout=1,
    )
    assert bl_res["broken_count"] == 2
    assert "203.0.113.5" not in bl_res["target"]
    assert all("SSRF" in (item["error"] or "") or "scheme" in (item["error"] or "").lower() for item in bl_res["broken_links"])

    # 5. batch_asset_downloader blocks %0d%0a and sanitizes destination_directory & path
    dl_res = execute_batch_asset_downloader(
        urls=["https://example.com/ok%0d%0a.txt"],
        destination_dir=str(tmp_path / "dl_203.0.113.5"),
    )
    assert dl_res["failed_downloads"] == 1
    assert "203.0.113.5" not in dl_res["destination_directory"]
    assert "[REDACTED-IP]" in dl_res["destination_directory"]


