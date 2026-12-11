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
        r"path=C:\Users\sampleuser\file C:\Users\Public\ok token=sk-test-abcdef1234567890"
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


def test_cycle_261_privacy_json_alt_ipv4_ssrf_feed_sitemap_redirects_and_bom_utf8(tmp_path, capsys):
    """Verify Cycle #261 JSON privacy boundaries, alt-IPv4 SSRF, feed/sitemap 302 redirect blocks, and BOM XML."""
    import json
    import pytest
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from web_scraping_lead_intel.tools._privacy import (
        safe_fetch_bytes,
        sanitize_url_and_ips,
        validate_external_http_url,
    )
    from web_scraping_lead_intel.tools.batch_asset_downloader import execute_batch_asset_downloader
    from web_scraping_lead_intel.tools.rss_atom_feed_monitor import execute_rss_atom_feed_monitor
    from web_scraping_lead_intel.tools.sitemap_robots_spider import (
        execute_sitemap_robots_spider,
        main as sitemap_cli_main,
    )

    # 1. Privacy brace/quote boundaries & short dotted SG. tokens
    raw_json = (
        '{"Authorization": "Bearer secret_abc_99", "sg": "SG.PrefixToken123456.s4", '
        '"win": "C:\\Users\\abdelrahman", "nix": "/home/abdelrahman"}'
    )
    cleaned = sanitize_url_and_ips(raw_json)
    assert sanitize_url_and_ips(cleaned) == cleaned
    for leak in ("secret_abc_99", "PrefixToken123456", ".s4", "abdelrahman"):
        assert leak not in cleaned
    assert '"Bearer [REDACTED-SECRET]"' in cleaned
    assert '"/home/[REDACTED-USER]"' in cleaned

    # 2. Offline hex/dword/octal IMDS, loopback, multicast & malformed port blocking
    for bad_host in ("0xa9fea9fe", "2852039166", "0251.0376.0251.0376", "0x7f000001", "2130706433", "224.0.0.1"):
        with pytest.raises(ValueError):
            validate_external_http_url(f"http://{bad_host}/latest")

    with pytest.raises(ValueError, match="Invalid TCP port"):
        validate_external_http_url("https://alice:pw123@203.0.113.5:99999/")
    with pytest.raises(ValueError, match="positive finite"):
        safe_fetch_bytes("https://example.com", timeout=float("nan"))

    # 3. 302 Redirect -> IMDS blocked by rss_atom_feed_monitor AND sitemap_robots_spider
    class _RedirectToIMDS(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    srv = HTTPServer(("127.0.0.1", 0), _RedirectToIMDS)
    port = srv.server_address[1]
    t = threading.Thread(target=lambda: (srv.handle_request(), srv.handle_request()), daemon=True)
    t.start()
    try:
        with pytest.raises(ValueError, match="SSRF"):
            execute_rss_atom_feed_monitor(target=f"http://127.0.0.1:{port}/rss.xml", allow_internal=True)
        with pytest.raises(ValueError, match="SSRF"):
            execute_sitemap_robots_spider(target=f"http://127.0.0.1:{port}/sitemap.xml", is_sitemap=True, allow_internal=True)
    finally:
        srv.server_close()
        t.join(timeout=2.0)

    # 4. UTF-8 BOM + Arabic RSS & sitemap XML parsing + UTF-8 JSON export + safe CLI error exit
    rss_bom = tmp_path / "feed_bom.xml"
    rss_bom.write_bytes(
        ('\ufeff<?xml version="1.0" encoding="utf-8"?>'
         '<rss version="2.0"><channel><title>مدونة الأمن</title>'
         '<item><title>تقرير أول</title><link>https://example.com/1</link></item>'
         '</channel></rss>').encode("utf-8")
    )
    rss_out = tmp_path / "feed_out.json"
    rss_res = execute_rss_atom_feed_monitor(target=str(rss_bom), is_file=True, output_path=str(rss_out))
    assert rss_res["feed"]["feed_title"] == "مدونة الأمن"
    assert "مدونة الأمن" in rss_out.read_text(encoding="utf-8")

    sm_bom = tmp_path / "sitemap_bom.xml"
    sm_bom.write_bytes(
        ('\ufeff<?xml version="1.0" encoding="utf-8"?>'
         '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
         '<url><loc>https://example.com/203.0.113.8</loc></url></urlset>').encode("utf-8")
    )
    sm_res = execute_sitemap_robots_spider(target=str(sm_bom), is_file=True, is_sitemap=True)
    assert sm_res["urls_count"] == 1
    assert "[REDACTED-IP]" in sm_res["urls"][0]["loc"]

    rc = sitemap_cli_main(["--target", "http://169.254.169.254/robots.txt"])
    assert rc == 1
    assert "SSRF" in capsys.readouterr().err

    dl_nan = execute_batch_asset_downloader(urls=["https://example.com/a.txt"], destination_dir=str(tmp_path), timeout=True)  # type: ignore[arg-type]
    assert dl_nan["failed_downloads"] == 1
    assert "positive finite" in (dl_nan["results"][0]["error"] or "")


def test_cycle_288_privacy_parens_social_host_spoof_seo_entities_and_downloader_guards(tmp_path, capsys):
    """Verify Cycle #288 parens/tab/whitespace privacy, social hostname spoofing fix, SEO entity unescaping, and downloader HMAC/caps."""
    import hashlib
    import pytest
    from web_scraping_lead_intel.tools._privacy import (
        sanitize_url_and_ips,
        validate_external_http_url,
    )
    from web_scraping_lead_intel.tools.broken_link_checker import _extract_links_from_html
    from web_scraping_lead_intel.tools.meta_seo_auditor import main as meta_cli_main

    # 1. Parenthesized URL/secret/path boundaries, escaped JSON Windows backslashes, 8-char SG., and tab/whitespace URL blocking
    raw = (
        r'(https://u:pw@203.0.113.5/hook) (password=pass_99) (/home/alice) '
        r'(C:\Users\alice) {"win": "C:\\Users\\alice"} sg=SG.abc12345.xyz1234567'
    )
    masked = sanitize_url_and_ips(raw)
    assert sanitize_url_and_ips(masked) == masked
    for leak in ("pw", "203.0.113.5", "pass_99", "alice", "abc12345", "xyz1234567"):
        assert leak not in masked
    assert "(https://[REDACTED-SECRET]@[REDACTED-IP]/hook)" in masked
    assert "(password=[REDACTED-SECRET])" in masked
    assert "(/home/[REDACTED-USER])" in masked
    assert "(C:\\Users\\[REDACTED-USER])" in masked
    assert '"C:\\\\Users\\\\[REDACTED-USER]"' in masked
    assert "sg=[REDACTED-SECRET]" in masked

    for bad_target in (123, "http://127.0.0.1\t80/", "https://example.com/%09bad", "http://example.com --flag/"):
        with pytest.raises(ValueError):
            validate_external_http_url(bad_target, allow_internal=True)  # type: ignore[arg-type]

    # 2. Lead extractor must match exact/subdomain hostnames only (never substring spoofing like fox.com or evil-x.com)
    spoof_html = tmp_path / "social_spoof.html"
    spoof_html.write_text(
        """<html><body>
        <a href="https://fox.com/news">Fox</a>
        <a href="https://evil-x.com/phish">EvilX</a>
        <a href="https://example.com/?ref=github.com">Ref</a>
        <a href="https://notlinkedin.com/in/fake">FakeIn</a>
        <a href="https://www.linkedin.com/company/acme">RealLinkedIn</a>
        <a href="https://u:tok_sec@x.com/acme">RealX</a>
        </body></html>""",
        encoding="utf-8",
    )
    lead_res = execute_lead_contact_extractor(target=str(spoof_html), is_file=True)
    socials = lead_res["data"]["social_profiles"]
    assert "github" not in socials
    assert socials.get("linkedin") == ["https://www.linkedin.com/company/acme"]
    assert len(socials.get("twitter", [])) == 1
    assert "tok_sec" not in socials["twitter"][0]

    # 3. Meta SEO auditor decodes HTML entities in title/description/visible text & catches SSRF in CLI
    seo_html = tmp_path / "entities_seo.html"
    seo_html.write_text(
        """<!DOCTYPE html><html lang="en"><head>
        <title>Security &amp; SEO Audit Guide 2026</title>
        <meta name="description" content="Complete technical guide for Search &amp; Reliability teams exceeding fifty characters.">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <meta property="og:title" content="Security &amp; SEO">
        <link rel="canonical" href="https://example.com/a?x=1&amp;y=2">
        <script type="application/ld+json">{"@type": "Organization", "name": "Alpha & Beta"}</script>
        </head><body><h1>Alpha &amp; Beta</h1></body></html>""",
        encoding="utf-8",
    )
    seo_res = execute_meta_seo_auditor(target=str(seo_html), is_file=True)
    assert seo_res["audit"]["title"] == "Security & SEO Audit Guide 2026"
    assert seo_res["audit"]["canonical"] == "https://example.com/a?x=1&y=2"
    assert seo_res["audit"]["json_ld_unmirrored"] == []
    assert meta_cli_main(["--target", "http://169.254.169.254/latest/meta-data/"]) == 1
    assert "SSRF" in capsys.readouterr().err

    # 4. Broken link checker HTML entity decoding & timeout guard
    links = _extract_links_from_html('<a href="https://example.com/search?a=1&amp;b=2">q</a>', "https://example.com")
    assert links == ["https://example.com/search?a=1&b=2"]
    for bad_t in (True, float("nan"), -1):
        with pytest.raises(ValueError):
            execute_broken_link_checker("https://example.com", link_list=["https://example.com"], timeout=bad_t)  # type: ignore[arg-type]

    # 5. Batch asset downloader SHA-256 verification (hmac.compare_digest) & bool max_workers clamping
    asset_file = tmp_path / "payload.bin"
    asset_file.write_bytes(b"deterministic-asset-bytes")
    good_sha = hashlib.sha256(b"deterministic-asset-bytes").hexdigest()
    dl_dir = tmp_path / "dl_hash_test"
    dl_ok = execute_batch_asset_downloader(
        urls=[asset_file.resolve().as_uri()],
        destination_dir=str(dl_dir),
        expected_hashes={asset_file.resolve().as_uri(): good_sha.upper()},
        max_workers=True,  # type: ignore[arg-type]
    )
    assert dl_ok["status"] == "success"
    assert dl_ok["successful_downloads"] == 1
    dl_bad = execute_batch_asset_downloader(
        urls=[asset_file.resolve().as_uri()],
        destination_dir=str(dl_dir),
        expected_hashes={asset_file.resolve().as_uri(): "0" * 64},
    )
    assert dl_bad["status"] == "partial_failure"
    assert dl_bad["results"][0]["verified"] is False


def test_cycle_316_privacy_0_8_url_idempotency_symlink_guards_and_tool_bounds(tmp_path, monkeypatch, capsys):
    """Verify Cycle #316 0.0.0.0/8 + 169.254 preservation, [REDACTED-IP] URL idempotency, symlink/ctl/atomic I/O, and bounds guards."""
    import pytest
    from web_scraping_lead_intel.tools import _privacy as priv_mod
    from web_scraping_lead_intel.tools import (
        broken_link_checker as bl_mod,
        dom_content_scraper as dom_mod,
        headless_page_snapshotter as snap_mod,
        lead_contact_extractor as lead_mod,
        meta_seo_auditor as seo_mod,
        rss_atom_feed_monitor as rss_mod,
        schema_org_microdata_extractor as schema_mod,
        sitemap_robots_spider as sm_mod,
        social_profile_finder as soc_mod,
    )

    # 1. 0.0.0.0/8 local IP + preserved link-local 169.254 mask slice + bracketed [REDACTED-IP] URL idempotency
    assert priv_mod.is_local_ip("0.1.2.3") is True
    assert "169.254.169.254" in priv_mod.sanitize_url_and_ips("169.254.169.254")
    url_once = priv_mod.sanitize_url_and_ips("https://203.0.113.5/feed http://0.1.2.3:8080/live")
    assert url_once == "https://[REDACTED-IP]/feed http://0.1.2.3:8080/live"
    assert priv_mod.sanitize_url_and_ips(url_once) == url_once

    # 2. Full ASCII control chars & %09 blocked in validate_external_http_url & downloader file:// URLs
    with pytest.raises(ValueError, match="control"):
        priv_mod.validate_external_http_url("https://example.com/\x1b", allow_internal=True)
    dl_tab = execute_batch_asset_downloader(urls=["file:///C:/tmp/evil%09.txt"], destination_dir=str(tmp_path / "dl_tab"))
    assert dl_tab["failed_downloads"] == 1
    assert "control character" in (dl_tab["results"][0]["error"] or "").lower()

    # 3. Headless snapshotter & DOM scraper validate bool/NaN timeout, retries, delay_seconds & sanitize CLI stderr
    for bad_t in (True, float("nan"), -1):
        with pytest.raises(ValueError, match="timeout"):
            snap_mod.execute_headless_page_snapshotter("https://example.com", str(tmp_path / "out.html"), timeout=bad_t)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="control"):
        snap_mod.execute_headless_page_snapshotter("https://example.com/%09", str(tmp_path / "out.html"))
    with pytest.raises(ValueError, match="retries"):
        dom_mod.execute_dom_content_scraper("https://example.com", "h1", retries=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="delay_seconds"):
        dom_mod.execute_dom_content_scraper("https://example.com", "h1", delay_seconds=float("nan"))

    assert dom_mod.main(["--target", "https://203.0.113.77/blocked", "--selector", "h1", "--file"]) == 1
    dom_err = capsys.readouterr().err
    assert "203.0.113.77" not in dom_err

    # 4. Extended DTD <!ELEMENT> block in rss_atom_feed_monitor
    with pytest.raises(ValueError, match="DOCTYPE|ENTITY|ELEMENT"):
        rss_mod._parse_feed("<!ELEMENT foo ANY><rss><channel></channel></rss>")

    # 5. Symlink/reparse input and output rejection across file readers & exporters
    sample_html = tmp_path / "page.html"
    sample_html.write_text("<html><body><h1>Hello</h1></body></html>", encoding="utf-8")

    sym_in = tmp_path / "sym_input.html"
    sym_out = tmp_path / "sym_output.json"
    monkeypatch.setattr(priv_mod, "is_symlink_or_reparse", lambda p: str(p).endswith(("sym_input.html", "sym_output.json")))
    with pytest.raises(ValueError, match="symlink/reparse"):
        lead_mod.execute_lead_contact_extractor(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        seo_mod.execute_meta_seo_auditor(target=str(sample_html), is_file=True, output_path=str(sym_out))
    with pytest.raises(ValueError, match="symlink/reparse"):
        sm_mod.execute_sitemap_robots_spider(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        rss_mod.execute_rss_atom_feed_monitor(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        schema_mod.execute_schema_org_microdata_extractor(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        soc_mod.execute_social_profile_finder(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        dom_mod.execute_dom_content_scraper(target=str(sym_in), selector="h1", is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        bl_mod.execute_broken_link_checker(target=str(sym_in), is_file=True)
    with pytest.raises(ValueError, match="symlink/reparse"):
        snap_mod.execute_headless_page_snapshotter(target="https://example.com", output_html_path=str(sym_out))
    with pytest.raises(ValueError, match="symlink/reparse"):
        execute_batch_asset_downloader(urls=["https://example.com/a.bin"], destination_dir=str(sym_in))


def test_cycle339_reparse_tag_precision_size_cap_atomic_fsync_schema_stderr_and_lead_guards(
    tmp_path, monkeypatch, capsys
):
    import threading
    import types
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import pytest
    from web_scraping_lead_intel.tools import _privacy
    from web_scraping_lead_intel.tools import (
        batch_asset_downloader as dl_mod,
        broken_link_checker as bl_mod,
        dom_content_scraper as dom_mod,
        lead_contact_extractor as lead_mod,
        meta_seo_auditor as seo_mod,
        rss_atom_feed_monitor as rss_mod,
        schema_org_microdata_extractor as schema_mod,
        sitemap_robots_spider as sm_mod,
        social_profile_finder as soc_mod,
    )

    # 1. Extended _KV_SECRET_RE + non-str redact_target_ip
    raw_secret = "x_auth_token=tok1 db_password='secret2' --proxy-pass=px3 smtp_pass: mail4"
    scrubbed = _privacy.sanitize_url_and_ips(raw_secret)
    for leak in ("tok1", "secret2", "px3", "mail4"):
        assert leak not in scrubbed
    assert _privacy.sanitize_url_and_ips(scrubbed) == scrubbed
    assert _privacy.redact_target_ip(123) == "[INVALID]"  # type: ignore[arg-type]

    # 2. Reparse tag precision: dangling symlink + OneDrive cloud tag vs NTFS junction
    dangling = tmp_path / "dangling_lead"
    with monkeypatch.context() as mp:
        mp.setattr(_privacy.os.path, "islink", lambda p: str(p) == str(dangling))
        mp.setattr(
            _privacy.os,
            "lstat",
            lambda p: (_ for _ in ()).throw(OSError("dangling"))
            if str(p) == str(dangling)
            else types.SimpleNamespace(
                st_mode=0o100644,
                st_file_attributes=0x400,
                st_reparse_tag=0x9000101A if "onedrive" in str(p) else (0xA0000003 if "junction" in str(p) else 0),
            ),
        )
        assert _privacy.is_symlink_or_reparse(str(dangling)) is True
        assert _privacy.is_symlink_or_reparse(str(tmp_path / "onedrive_page.html")) is False
        assert _privacy.is_symlink_or_reparse(str(tmp_path / "junction_dir")) is True

    # 3. Dynamic _MAX_LOCAL_HTML_BYTES input cap
    big_xml = tmp_path / "big_feed.xml"
    big_xml.write_text("<rss><channel><title>Big Feed Payload</title></channel></rss>", encoding="utf-8")
    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "_MAX_LOCAL_HTML_BYTES", 16)
        with pytest.raises(ValueError, match="exceeds maximum allowed size"):
            rss_mod.execute_rss_atom_feed_monitor(target=str(big_xml), is_file=True)
        with pytest.raises(ValueError, match="exceeds maximum allowed size"):
            sm_mod.execute_sitemap_robots_spider(target=str(big_xml), is_file=True)
        with pytest.raises(ValueError, match="exceeds maximum allowed size"):
            seo_mod.execute_meta_seo_auditor(target=str(big_xml), is_file=True)

    # 4. _atomic_binary_write fsync + rollback preservation
    atomic_out = tmp_path / "atomic_lead.json"
    atomic_out.write_bytes(b"KEEP_DATA")
    fsync_fds = []
    real_fsync = _privacy.os.fsync
    with monkeypatch.context() as mp:
        mp.setattr(_privacy.os, "fsync", lambda fd: (fsync_fds.append(fd), real_fsync(fd))[1])
        _privacy.atomic_write_text(str(atomic_out), '{"ok": true}')
        assert len(fsync_fds) == 1
        assert atomic_out.read_bytes() == b'{"ok": true}'
    with pytest.raises(RuntimeError, match="boom"):
        with _privacy._atomic_binary_write(str(atomic_out)) as fh:
            fh.write(b"BAD")
            raise RuntimeError("boom")
    assert atomic_out.read_bytes() == b'{"ok": true}'
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".leadintel_") and p.name.endswith(".tmp")]

    # 5. schema_org_microdata_extractor.main sanitizes CLI stderr
    rc = schema_mod.main(["--target", "https://user:secret99@203.0.113.55/page"])
    assert rc == 1
    schema_err = capsys.readouterr().err
    assert "secret99" not in schema_err
    assert "203.0.113.55" not in schema_err
    assert "[REDACTED-IP]" in schema_err

    # 6. meta_seo_auditor blocks 302 -> IMDS via safe_fetch_bytes
    class _SeoRedirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
            self.end_headers()

        def log_message(self, format: str, *args) -> None:
            return

    srv = HTTPServer(("127.0.0.1", 0), _SeoRedirect)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.handle_request, daemon=True)
    t.start()
    try:
        with pytest.raises(ValueError, match="SSRF"):
            seo_mod.execute_meta_seo_auditor(target=f"http://127.0.0.1:{port}/seo", allow_internal=True)
    finally:
        srv.server_close()
        t.join(timeout=2.0)

    # 7. batch_asset_downloader rejects symlink file:// sources & cleans up failed partial wb files
    src_bin = tmp_path / "sym_asset.bin"
    src_bin.write_bytes(b"hello")
    dl_dest = tmp_path / "dl_cleanup"
    with monkeypatch.context() as mp:
        mp.setattr(dl_mod, "is_symlink_or_reparse", lambda p: "sym_asset.bin" in str(p))
        res_sym = dl_mod.execute_batch_asset_downloader(urls=[src_bin.resolve().as_uri()], destination_dir=str(dl_dest))
        assert res_sym["failed_downloads"] == 1
        assert "symlink/reparse" in (res_sym["results"][0]["error"] or "")

    class _ErrStream:
        def getcode(self):
            return 200

        def read(self, n):
            raise OSError("network dropped mid-stream")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with monkeypatch.context() as mp:
        mp.setattr(dl_mod.urllib.request, "urlopen", lambda *a, **kw: _ErrStream())
        res_fail = dl_mod.execute_batch_asset_downloader(
            urls=[src_bin.resolve().as_uri()],
            destination_dir=str(dl_dest),
        )
        assert res_fail["failed_downloads"] == 1
        assert not (dl_dest / "sym_asset.bin").exists()

    # 8. broken_link_checker handles non-str link_list item + target/selector non-str checks across tools
    bl_non_str = bl_mod.execute_broken_link_checker(target="https://example.com", link_list=[123])  # type: ignore[list-item]
    assert bl_non_str["broken_count"] == 1
    assert "string" in (bl_non_str["broken_links"][0]["error"] or "")
    with pytest.raises(ValueError, match="selector"):
        dom_mod.execute_dom_content_scraper("https://example.com", "")
    for fn in (
        lambda: bl_mod.execute_broken_link_checker(123),  # type: ignore[arg-type]
        lambda: dom_mod.execute_dom_content_scraper(123, "h1"),  # type: ignore[arg-type]
        lambda: lead_mod.execute_lead_contact_extractor(123),  # type: ignore[arg-type]
        lambda: seo_mod.execute_meta_seo_auditor(123),  # type: ignore[arg-type]
        lambda: rss_mod.execute_rss_atom_feed_monitor(123),  # type: ignore[arg-type]
        lambda: schema_mod.execute_schema_org_microdata_extractor(123),  # type: ignore[arg-type]
        lambda: sm_mod.execute_sitemap_robots_spider(123),  # type: ignore[arg-type]
        lambda: soc_mod.execute_social_profile_finder(123),  # type: ignore[arg-type]
    ):
        with pytest.raises(ValueError, match="non-empty string"):
            fn()


def test_cycle_366_nonnumeric_port_ancestor_junctions_imds_and_feed_guards(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify nonnumeric-port/X-CSRF scrubbing, ancestor junctions, IMDS hosts, batch urls type, and malformed XML feeds."""
    import os
    from types import SimpleNamespace
    import pytest
    from web_scraping_lead_intel.tools import _privacy
    from web_scraping_lead_intel.tools.batch_asset_downloader import execute_batch_asset_downloader
    from web_scraping_lead_intel.tools.rss_atom_feed_monitor import execute_rss_atom_feed_monitor

    # 1. Privacy scrubbing handles nonnumeric port idempotently, X-Auth/CSRF headers, and non-str inputs
    leaked = (
        "InvalidURL: nonnumeric port: 'scrape:pw99@203.0.113.12' | "
        "X-Auth-Token: hdr_ws1 | X-CSRF-Token: hdr_csrf2 | session_token=sess_ws3"
    )
    scrubbed = _privacy.sanitize_url_and_ips(leaked)
    assert _privacy.sanitize_url_and_ips(scrubbed) == scrubbed
    for secret in ("scrape:pw99", "hdr_ws1", "hdr_csrf2", "sess_ws3", "203.0.113.12"):
        assert secret not in scrubbed
    assert "[REDACTED-SECRET]@" in scrubbed
    assert _privacy.sanitize_url_and_ips(None) == ""  # type: ignore[arg-type]
    assert _privacy.is_local_ip(None) is False  # type: ignore[arg-type]

    # 2. Cloud IMDS endpoints (Azure WireServer / Oracle IMDS) blocked even when allow_internal=True
    for bad_url in (
        "http://168.63.129.16/metadata",
        "http://192.0.0.192/opc/v2/instance/",
        "http://metadata.azure.internal/",
    ):
        with pytest.raises(ValueError, match="SSRF protection"):
            _privacy.validate_external_http_url(bad_url, allow_internal=True)

    # 3. Ancestor NTFS junction traversal blocked across local file, output path, output dir & batch file:// source
    junc_dir = tmp_path / "junc_scrape"
    junc_dir.mkdir()
    child_file = junc_dir / "feed.xml"
    child_file.write_text("<rss><channel><title>Hi</title></channel></rss>", encoding="utf-8")

    orig_lstat = os.lstat

    def _fake_lstat(p: object):
        if Path(p) == junc_dir:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=0xA0000003)
        return orig_lstat(p)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(os, "lstat", _fake_lstat)
        assert _privacy.has_symlink_or_reparse_ancestor(child_file) is True
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.validate_safe_local_file(str(child_file))
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.validate_safe_output_path(str(junc_dir / "out" / "res.json"))
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.validate_safe_output_dir(str(junc_dir / "assets"))
        batch_res = execute_batch_asset_downloader(
            urls=[child_file.resolve().as_uri()],
            destination_dir=str(tmp_path / "safe_dl"),
        )
        assert batch_res["failed_downloads"] == 1
        assert "symlink/reparse" in (batch_res["results"][0]["error"] or "")

    # 4. batch_asset_downloader rejects str urls & rss_atom_feed_monitor wraps malformed XML cleanly
    with pytest.raises(ValueError, match="urls"):
        execute_batch_asset_downloader(urls="https://example.com/a.png", destination_dir=str(tmp_path / "dl"))  # type: ignore[arg-type]
    bad_xml = tmp_path / "bad.xml"
    bad_xml.write_text("<rss><unclosed>", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed XML feed"):
        execute_rss_atom_feed_monitor(str(bad_xml), is_file=True)


def test_cycle_394_zone_ipv6_xsrf_unc_smb_reserved_filename_and_feed_title_scrubbing(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify bracketed/%zone IPv6 + XSRF scrubbing, file:// UNC SMB blocks, Windows device filename safety, and RSS feed_title sanitization."""
    import os
    import stat
    from types import SimpleNamespace
    from web_scraping_lead_intel.tools import _privacy
    from web_scraping_lead_intel.tools.batch_asset_downloader import (
        _safe_destination_file,
        execute_batch_asset_downloader,
    )
    from web_scraping_lead_intel.tools.rss_atom_feed_monitor import _parse_feed

    # 1. Bracketed/%zone IPv6 + XSRF scrubbing + partial stat S_ISLNK check
    assert _privacy.is_local_ip("[fe80::1%eth0]") is True
    assert _privacy.is_local_ip("[::1]") is True

    raw = (
        "peer=[2001:db8::1%eth0] bare=2001:db8::2%wlan0 mapped=::ffff:203.0.113.5%eth0 "
        "local=[fe80::1%eth0] hdr='X-XSRF-Token: xsrf_tok_1' --x-xsrf-token=xsrf_tok_2 csrftoken=csrf_tok_3"
    )
    cleaned = _privacy.sanitize_url_and_ips(raw)
    assert _privacy.sanitize_url_and_ips(cleaned) == cleaned
    for leak in ("2001:db8::1", "2001:db8::2", "203.0.113.5", "xsrf_tok_1", "xsrf_tok_2", "csrf_tok_3", "[[REDACTED-IP]]"):
        assert leak not in cleaned
    assert "local=[fe80::1%eth0]" in cleaned
    assert "peer=[REDACTED-IP]" in cleaned
    assert "bare=[REDACTED-IP]" in cleaned
    assert "mapped=[REDACTED-IP]" in cleaned

    sample = tmp_path / "stub.html"
    sample.write_text("<h1>ok</h1>", encoding="utf-8")
    monkeypatch.setattr(os.path, "islink", lambda _p: False)
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample) is True
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample) is False
    monkeypatch.undo()

    # 2. Remote UNC file:// URLs blocked before network SMB/NTLM leak & Windows reserved filenames prefixed cleanly
    unc_res = execute_batch_asset_downloader(
        urls=["file://203.0.113.99/share/loot.bin"],
        destination_dir=str(tmp_path / "dl_smb"),
    )
    assert unc_res["failed_downloads"] == 1
    assert "SMB" in (unc_res["results"][0]["error"] or "")
    assert "203.0.113.99" not in (unc_res["results"][0]["url"] or "")
    assert _safe_destination_file("https://example.com/assets/CON.txt", str(tmp_path)).name == "_CON.txt"
    assert _safe_destination_file("https://example.com/assets/nul", str(tmp_path)).name == "_nul"

    # 3. RSS/Atom feed_title sanitizes leaked public IP/userinfo secrets cleanly
    feed = _parse_feed("<rss><channel><title>Feed from https://u:pw@203.0.113.50/rss</title></channel></rss>")
    assert "u:pw" not in feed["feed_title"]
    assert "203.0.113.50" not in feed["feed_title"]
    assert "[REDACTED-SECRET]@[REDACTED-IP]" in feed["feed_title"]


def test_cycle_418_apikey_unc_snapshotter_toctou_bounded_read_and_asset_dest_guard(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify ApiKey/Api-Key scrubbing, snapshotter file:// UNC SMB + junction blocks, atomic TOCTOU, bounded read_safe_local_bytes, and downloader destination TOCTOU."""
    from pathlib import Path as _Path
    import pytest
    from web_scraping_lead_intel.tools import _privacy
    from web_scraping_lead_intel.tools.batch_asset_downloader import _download_asset
    from web_scraping_lead_intel.tools.headless_page_snapshotter import execute_headless_page_snapshotter
    from web_scraping_lead_intel.tools.meta_seo_auditor import execute_meta_seo_auditor

    # 1. ApiKey / Api-Key scrubbing + idempotence + --api-key separation
    sample = (
        "Authorization: ApiKey Secret~Key_987654 "
        "Proxy-Authorization: Api-Key Proxy~Secret_1234 "
        "standalone ApiKey standAlone~Key12345 "
        "--api-key cliSecret99 "
        "token=ApiKey [REDACTED-SECRET]"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for leak in ("Secret~Key_987654", "Proxy~Secret_1234", "standAlone~Key12345", "cliSecret99"):
        assert leak not in once

    # 2. Fail-closed ancestor guard & pre-os.replace TOCTOU check in _atomic_binary_write
    assert _privacy.has_symlink_or_reparse_ancestor(None) is True
    assert _privacy.has_symlink_or_reparse_ancestor("bad\x00path") is True
    out_file = tmp_path / "toctou.json"
    calls = {"n": 0}
    real_has_anc = _privacy.has_symlink_or_reparse_ancestor

    def _toctou_anc(p):
        calls["n"] += 1
        if str(p).endswith("toctou.json") and calls["n"] >= 3:
            return True
        return real_has_anc(p)

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", _toctou_anc)
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.atomic_write_text(str(out_file), "{}")

    # 3. Headless page snapshotter blocks remote file:// SMB UNC URLs and symlinked file:// local targets
    snap_out = tmp_path / "snap.html"
    with pytest.raises(ValueError, match="SMB"):
        execute_headless_page_snapshotter("file://203.0.113.99/share/loot.html", str(snap_out))
    local_html = tmp_path / "local.html"
    local_html.write_text("<html><title>Hi</title></html>", encoding="utf-8")
    with monkeypatch.context() as mp:
        mp.setattr(
            "web_scraping_lead_intel.tools.headless_page_snapshotter.is_symlink_or_reparse",
            lambda p: str(p) == str(local_html),
        )
        with pytest.raises(ValueError, match="symlink/reparse"):
            execute_headless_page_snapshotter(_Path(local_html).as_uri(), str(snap_out))

    # 4. Bounded TOCTOU read_safe_local_bytes guard in SEO auditor
    real_open = open

    class _GrowingHtml:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return b"<" * 65

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "_MAX_LOCAL_HTML_BYTES", 64)
        mp.setattr("builtins.open", lambda *a, **k: _GrowingHtml() if str(a[0]) == str(local_html) else real_open(*a, **k))
        with pytest.raises(ValueError, match="maximum allowed size"):
            execute_meta_seo_auditor(str(local_html), is_file=True)

    # 5. Asset downloader blocks pre-open destination TOCTOU symlink swap cleanly
    src_asset = tmp_path / "src_logo.png"
    src_asset.write_bytes(b"\x89PNG\r\n\x1a\n")
    dest_dir = tmp_path / "assets"
    dest_dir.mkdir()
    dest_checks = {"n": 0}
    real_dl_is_link = is_symlink_or_reparse = _privacy.is_symlink_or_reparse

    def _dest_toctou(p):
        if str(p).endswith("src_logo.png"):
            dest_checks["n"] += 1
            if dest_checks["n"] >= 3:
                return True
        return real_dl_is_link(p)

    with monkeypatch.context() as mp:
        mp.setattr("web_scraping_lead_intel.tools.batch_asset_downloader.is_symlink_or_reparse", _dest_toctou)
        mp.setattr(_privacy, "is_symlink_or_reparse", _dest_toctou)
        dl_res = _download_asset(_Path(src_asset).as_uri(), str(dest_dir))
        assert dl_res["status"] == "failed"
        assert "symlink/reparse" in (dl_res["error"] or "")


def test_cycle_442_hyphen_prose_cli_flags_cross_origin_redirects_fail_closed_and_toctou(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify hyphenated prose preservation, cross-origin redirect header stripping, fail-closed lstat, dual lstat/fstat S_ISREG, and downloader post-write TOCTOU checks."""
    import os
    import stat
    import urllib.request
    from types import SimpleNamespace
    import pytest
    from web_scraping_lead_intel.tools import _privacy
    from web_scraping_lead_intel.tools.batch_asset_downloader import _download_asset

    sample = (
        "prose: non-bearer header, non-basic item, non-token value, non-api-key header, non-secret value | "
        "-api-key cliTok1 -token=cliTok2 --secret cliTok3 token=ApiKey Secret~Auth99"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for kept in ("non-bearer header", "non-basic item", "non-token value", "non-api-key header", "non-secret value", "token=ApiKey [REDACTED-SECRET]"):
        assert kept in once
    for leak in ("cliTok1", "cliTok2", "cliTok3", "Secret~Auth99"):
        assert leak not in once

    handler = _privacy.make_safe_redirect_handler(allow_internal=False)()
    orig_req = urllib.request.Request(
        "https://example.com/start",
        headers={"Authorization": "Bearer secretTok", "Cookie": "sid=abc", "Accept": "text/html"},
    )
    redir_req = handler.redirect_request(orig_req, None, 302, "Found", {}, "https://cdn.example.org/next")
    assert redir_req is not None
    assert "Authorization" not in redir_req.headers
    assert "Cookie" not in redir_req.headers
    assert redir_req.headers.get("Accept") == "text/html"

    assert _privacy.is_symlink_or_reparse(None) is True
    assert _privacy.is_symlink_or_reparse("   ") is True
    assert _privacy.is_symlink_or_reparse("bad\x00path") is True
    assert _privacy.is_symlink_or_reparse(tmp_path / "missing_page.html") is False

    html_file = tmp_path / "page.html"
    html_file.write_text("<html></html>", encoding="utf-8")

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", lambda _p: (_ for _ in ()).throw(PermissionError("denied")))
        assert _privacy.is_symlink_or_reparse(html_file) is True

    fifo_stub = SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_file_attributes=0, st_ino=10, st_dev=1, st_size=13)
    reg_stub = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0, st_ino=20, st_dev=1, st_size=13)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: fifo_stub)
        with pytest.raises(ValueError, match="non-regular"):
            _privacy.validate_safe_local_file(str(html_file))
        with pytest.raises(ValueError, match="non-regular"):
            _privacy.read_safe_local_bytes(str(html_file))

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: reg_stub)
        mp.setattr(os, "fstat", lambda _fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_ino=999, st_dev=1, st_size=13))
        with pytest.raises(ValueError, match="concurrently"):
            _privacy.read_safe_local_bytes(str(html_file))

    src_asset = tmp_path / "logo.png"
    src_asset.write_bytes(b"\x89PNG\r\n\x1a\n")
    out_dir = tmp_path / "dl"
    out_dir.mkdir()
    with monkeypatch.context() as mp:
        mp.setattr(
            "web_scraping_lead_intel.tools.batch_asset_downloader.verify_open_regular_fd",
            lambda *_a, **_k: (_ for _ in ()).throw(ValueError("Refusing downloaded asset modified concurrently")),
        )
        dl_res = _download_asset(src_asset.as_uri(), str(out_dir))
        assert dl_res["status"] == "failed"
        assert "concurrently" in (dl_res["error"] or "")


def test_cycle_467_hyphen_prose_kv_seo_canonical_sitemap_sq_and_snapshot_toctou(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify hyphenated prose & non-secret KV guards, relative canonical & local path guard in SEO auditor, single-quoted sitemap xmlns, and file:// TOCTOU read in snapshotter."""
    import builtins
    import pytest
    from web_scraping_lead_intel.tools import (
        _privacy,
        headless_page_snapshotter as snap_mod,
        meta_seo_auditor as seo_mod,
        sitemap_robots_spider as spider_mod,
    )

    sample = (
        "notes: non-bearer check-up, basic check-up complete, token pre-flight passed, "
        "apikey rotation schedule, api-key read-only mode, non-secret=keepme, non-token=safe | "
        "real node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 secret=topSecret12"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for kept in (
        "non-bearer check-up",
        "basic check-up complete",
        "token pre-flight passed",
        "apikey rotation schedule",
        "api-key read-only mode",
        "non-secret=keepme",
        "non-token=safe",
    ):
        assert kept in once
    for secret in ("tokNode88", "Secret-Auth99", "ab_cd12", "topSecret12"):
        assert secret not in once

    rel_canon_html = (
        '<html lang="en"><head><title>Valid SEO Title Here Long Enough</title>'
        '<meta name="description" content="A clean description exceeding fifty characters for proper validation">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta property="og:title" content="Test">'
        '<link rel="canonical" href="/blog/relative-path">'
        '</head><body><h1>Heading</h1></body></html>'
    )
    seo_audit = seo_mod._audit_seo_metadata(rel_canon_html)
    assert any("absolute http(s)" in issue for issue in seo_audit["issues"])

    with pytest.raises(FileNotFoundError, match="Local file not found"):
        seo_mod.execute_meta_seo_auditor(str(tmp_path))

    import os
    import stat
    from types import SimpleNamespace
    probe_seo = tmp_path / "fifo_probe.html"
    probe_seo.write_text("<html></html>", encoding="utf-8")
    fifo_stub = SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_file_attributes=0, st_ino=10, st_dev=1, st_size=13)
    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: fifo_stub)
        with pytest.raises(ValueError, match="non-regular"):
            seo_mod.execute_meta_seo_auditor(str(probe_seo))

    sq_xml = (
        "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
        "<url><loc>https://example.com/docs</loc><priority>0.8</priority></url>"
        "</urlset>"
    )
    parsed_urls = spider_mod._parse_sitemap_xml(sq_xml)
    assert len(parsed_urls) == 1
    assert parsed_urls[0]["loc"] == "https://example.com/docs"

    src_html = tmp_path / "snap_src.html"
    src_html.write_text("<html><body>ok</body></html>", encoding="utf-8")
    out_snap = tmp_path / "snap_out.html"
    real_import = builtins.__import__

    def _no_pw(name, *a, **kw):
        if name.startswith("playwright"):
            raise ImportError("playwright disabled in test")
        return real_import(name, *a, **kw)

    with monkeypatch.context() as mp:
        mp.setattr(builtins, "__import__", _no_pw)
        mp.setattr(
            snap_mod,
            "read_safe_local_bytes",
            lambda *_a, **_k: (_ for _ in ()).throw(ValueError("Refusing file modified concurrently")),
        )
        with pytest.raises(ValueError, match="concurrently"):
            snap_mod.execute_headless_page_snapshotter(src_html.as_uri(), str(out_snap))


def test_cycle_488_hyphen_kv_compound_arabic_rtl_seo_data_alt_hreflang_and_prefixed_sitemap() -> None:
    """Verify hyphenated KV redaction, Arabic RTL & data-alt/empty-H1/hreflang SEO checks, and prefixed XML sitemap parsing."""
    from web_scraping_lead_intel.tools import (
        _privacy,
        meta_seo_auditor as seo_mod,
        sitemap_robots_spider as spider_mod,
    )

    sample = (
        "non-secret=keepme non-token=safe non-password=keep non-auth=keep "
        "basic check-up complete token pre-flight passed api-key read-only mode "
        "node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 "
        "app-token=\"HyphenTok88\" helper-203.0.113.77-token=secretVal99.cmd"
    )
    cleaned = _privacy.sanitize_url_and_ips(sample)
    assert _privacy.sanitize_url_and_ips(cleaned) == cleaned
    for kept in (
        "non-secret=keepme",
        "non-token=safe",
        "non-password=keep",
        "non-auth=keep",
        "basic check-up complete",
        "token pre-flight passed",
        "api-key read-only mode",
    ):
        assert kept in cleaned
    for leak in ("tokNode88", "Secret-Auth99", "ab_cd12", "HyphenTok88", "secretVal99", "203.0.113.77"):
        assert leak not in cleaned
    assert "node[foo-Bearer [REDACTED-SECRET]]" in cleaned
    assert 'app-token="[REDACTED-SECRET]"' in cleaned
    assert "helper-[REDACTED-IP]-token=[REDACTED-SECRET]" in cleaned

    ar_bad_html = (
        '<html lang="ar"><head><title>دليل الأمان وتحسين محركات البحث الكامل</title>'
        '<meta name="description" content="دليل تقني متكامل لتحسين ظهور المشاريع البرمجية العربية في محركات البحث.">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta property="og:title" content="دليل الأمان">'
        '<link rel="canonical" href="https://example.com/ar/">'
        '<link rel="alternate" href="https://example.com/en/" hreflang="en">'
        '<link rel="alternate" hreflang="ar" href="https://example.com/ar/">'
        '</head><body><h1>   </h1><img src="/logo.png" data-alt="placeholder"></body></html>'
    )
    audit_bad = seo_mod._audit_seo_metadata(ar_bad_html)
    assert any("dir='rtl'" in issue for issue in audit_bad["issues"])
    assert audit_bad["h1_count"] == 0
    assert audit_bad["images_missing_alt"] == 1
    assert {"hreflang": "en", "href": "https://example.com/en/"} in audit_bad["hreflang_links"]
    assert {"hreflang": "ar", "href": "https://example.com/ar/"} in audit_bad["hreflang_links"]

    ar_good_html = ar_bad_html.replace('<html lang="ar">', '<html lang="ar" dir="rtl">').replace("<h1>   </h1>", "<h1>دليل الأمان</h1>")
    audit_good = seo_mod._audit_seo_metadata(ar_good_html)
    assert not any("dir='rtl'" in issue for issue in audit_good["issues"])
    assert audit_good["h1_count"] == 1

    prefixed_sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sm:urlset xmlns:sm="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sm:url><sm:loc>https://example.com/ar/</sm:loc>"
        "<sm:lastmod>2026-12-08</sm:lastmod><sm:priority>0.9</sm:priority></sm:url>"
        "</sm:urlset>"
    )
    sm_entries = spider_mod._parse_sitemap_xml(prefixed_sitemap)
    assert sm_entries == [
        {"loc": "https://example.com/ar/", "lastmod": "2026-12-08", "priority": "0.9", "type": "url"}
    ]


def test_cycle_507_rss_prefixed_xmlns_lead_version_filter_head_405_and_seo_attrs(monkeypatch) -> None:
    """Verify prefixed & single-quoted XML feed parsing, npm/asset false-positive email filtering, Arabic phone numerals, HTTP 405 HEAD->GET fallback, and SEO token-boundary checks."""
    import io
    import urllib.error
    import urllib.request
    import pytest
    from web_scraping_lead_intel.tools import (
        broken_link_checker as bl_mod,
        lead_contact_extractor as lead_mod,
        meta_seo_auditor as seo_mod,
        rss_atom_feed_monitor as rss_mod,
    )

    # 1. Prefixed Atom & WordPress RSS + single-quoted xmlns + NUL guard
    atom_prefixed = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<atom:feed xmlns:atom='http://www.w3.org/2005/Atom'>"
        "<atom:title>Security Feed</atom:title>"
        "<atom:entry><atom:title>Advisory 1</atom:title>"
        "<atom:link href='https://example.com/adv-1'/><atom:published>2026-12-08</atom:published></atom:entry>"
        "</atom:feed>"
    )
    parsed_atom = rss_mod._parse_feed(atom_prefixed)
    assert parsed_atom["feed_type"] == "atom"
    assert parsed_atom["feed_title"] == "Security Feed"
    assert parsed_atom["item_count"] == 1
    assert parsed_atom["items"][0]["link"] == "https://example.com/adv-1"

    wp_rss = (
        '<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<channel><title>Tech Blog</title>"
        "<item><title>Post</title><link>https://example.com/p</link><dc:creator>Abdelrahman</dc:creator></item>"
        "</channel></rss>"
    )
    parsed_rss = rss_mod._parse_feed(wp_rss)
    assert parsed_rss["feed_type"] == "rss"
    assert parsed_rss["item_count"] == 1
    with pytest.raises(ValueError, match="NUL"):
        rss_mod._parse_feed("<rss>\x00</rss>")

    # 2. Lead contact extractor filters react@18.2.0 / asset extensions & extracts Arabic phone digits
    sample_html = (
        '<p>Script ref react@18.2.0 @babel/core@7.24.0 font@2x.woff2 img@3x.avif</p>'
        '<p>Contact: abdelrahman@example.com or support@xn--mgbh0fb.example | Tel: +٢٠ ١٠١ ٢٣٤ ٥٦٧٨</p>'
    )
    leads = lead_mod._extract_from_html(sample_html)
    assert leads["emails"] == ["abdelrahman@example.com", "support@xn--mgbh0fb.example"]
    assert any("20 101 234 5678" in p for p in leads["phones"])

    # 3. broken_link_checker falls back to GET when HEAD raises HTTP 405 Method Not Allowed
    class _FakeResp:
        def __init__(self, code: int, url: str) -> None:
            self._code = code
            self._url = url
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def getcode(self) -> int: return self._code
        def geturl(self) -> str: return self._url

    def _fake_urlopen(req, timeout=5):
        if req.get_method() == "HEAD":
            raise urllib.error.HTTPError(req.full_url, 405, "Method Not Allowed", {}, io.BytesIO(b""))
        return _FakeResp(200, req.full_url)

    with monkeypatch.context() as mp:
        mp.setattr(urllib.request, "urlopen", _fake_urlopen)
        chk = bl_mod._check_single_url("https://example.com/api-endpoint")
        assert chk["alive"] is True
        assert chk["status_code"] == 200

    # 4. meta_seo_auditor ignores non-target data attributes containing _blank and handles spaced attrs
    spaced_html = (
        '<html lang = "ar" dir = "rtl"><head>'
        '<title>دليل الأمان والتحليل المتكامل للمواقع</title>'
        '<meta name="description" content="شرح عملي مفصل لإعداد معايير السيو والحماية في المشاريع العربية الحديثة.">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta property="og:title" content="دليل الأمان">'
        '<link rel = "canonical" href = "https://example.com/ar/">'
        '</head><body><h1>دليل الأمان</h1>'
        '<a href="/p" data-mode="_blank">internal</a>'
        '<a href="https://ext.example" target="_blank" data-hint="noopener">missing rel</a>'
        '</body></html>'
    )
    seo_res = seo_mod._audit_seo_metadata(spaced_html)
    assert seo_res["html_lang"] == "ar" and seo_res["html_dir"] == "rtl"
    assert seo_res["canonical"] == "https://example.com/ar/"
    assert seo_res["unsafe_blank_links"] == 1





