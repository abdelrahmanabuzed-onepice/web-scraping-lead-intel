# Web Scraping & Lead Intelligence

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Portfolio Hub](https://img.shields.io/badge/Portfolio-web--scraping--lead--intel-0ea5e9)](https://abdelrahmanabuzed-onepice.github.io/#web-scraping-lead-intel)

A Python collection of web extraction, link verification, SEO telemetry, and structured semantic intelligence tools.

## Architecture

```text
[ Target Web Infrastructure ]
  │   ├── Static & Dynamic HTML Webpages
  │   ├── Robots.txt Policies & XML Sitemaps
  │   └── RSS / Atom Syndication Feeds
  ▼
[ Crawling & Extraction Engine ]
  │   ├── Business Contact Extraction (Emails, Phones)
  │   ├── On-Page Technical SEO Health Scoring
  │   ├── Robots & Sitemap Route Enumeration
  │   ├── Concurrent Broken Link Validation (404/500)
  │   ├── Schema.org & JSON-LD Entity Discovery
  │   ├── CSS Selector Content Scraper
  │   ├── DOM Snapshot & Visual Archival
  │   ├── Syndication Feed Publication Polling
  │   ├── Brand Social Presence & Profile Discovery
  │   └── Concurrent Resumable Asset Downloader (SHA-256)
  ▼
[ Output Datasets ]
  ├── Verified Lead Records & Social Graphs
  ├── Technical SEO Diagnostics & Audit Reports
  └── Local Content Archives & Integrity Verified Media
```

## Tool Inventory

| Tool | Module | Description |
|---|---|---|
| Lead Contact Extractor | `lead_contact_extractor.py` | Scrapes verified business emails, phone numbers, and profile links |
| Meta SEO Auditor | `meta_seo_auditor.py` | Evaluates titles, descriptions, canonical tags, and OpenGraph scores |
| Sitemap & Robots Spider | `sitemap_robots_spider.py` | Dissects crawl policies and enumerates indexable routes from sitemaps |
| Broken Link Checker | `broken_link_checker.py` | Concurrently audits hyperlink responsiveness, dead targets, and redirects |
| Schema.org Extractor | `schema_org_microdata_extractor.py` | Extracts structured JSON-LD entities and Microdata declarations |
| DOM Content Scraper | `dom_content_scraper.py` | Targets DOM nodes using CSS selectors with retry and pacing controls |
| Headless Page Snapshotter | `headless_page_snapshotter.py` | Captures DOM snapshots and screenshots with HTTP/browser fallbacks |
| RSS/Atom Feed Monitor | `rss_atom_feed_monitor.py` | Polls XML syndication feeds to track newly published articles |
| Social Profile Finder | `social_profile_finder.py` | Discovers brand presence across LinkedIn, GitHub, Twitter, and YouTube |
| Batch Asset Downloader | `batch_asset_downloader.py` | Downloads media asset streams concurrently with SHA-256 integrity checks |

## Quickstart

### Installation

```bash
git clone https://github.com/abdelrahmanabuzed-onepice/web-scraping-lead-intel.git
cd web-scraping-lead-intel
pip install -e .
```

### Usage Examples

Run via unified CLI dispatcher:

```bash
# Display CLI help
leadintel-cli --help

# Extract business contact information
leadintel-cli contact-extract --target https://example.com --output leads.json

# Audit on-page SEO health
leadintel-cli seo-audit --target https://example.com --output seo_report.json

# Scan for broken hyperlinks
leadintel-cli check-links --target https://example.com --workers 8
```

Or execute individual tool scripts directly:

```bash
python src/web_scraping_lead_intel/tools/meta_seo_auditor.py --target https://example.com
```

## Testing

Execute the unit test suite:

```bash
pytest tests/
```

## Author & Bilingual Summary (نبذة عربية)

Abdelrahman Abouzed — [GitHub `@abdelrahmanabuzed-onepice`](https://github.com/abdelrahmanabuzed-onepice) • [Portfolio Hub (`#web-scraping-lead-intel`)](https://abdelrahmanabuzed-onepice.github.io/#web-scraping-lead-intel) • [100 Python Automation Arsenal](https://github.com/abdelrahmanabuzed-onepice/100-python-automation-arsenal) • [Data Pipeline Automation](https://github.com/abdelrahmanabuzed-onepice/data-pipeline-automation).

**بالعربية:** أدوات استخراج بيانات الويب وفحص التوافق مع محركات البحث (SEO & JSON-LD) وتنظيف قوائم التواصل وحماية الصادرات الجدولية CSV مع منع SSRF وحجب العناوين العامة.
