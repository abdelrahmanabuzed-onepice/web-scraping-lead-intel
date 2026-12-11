"""Web lead contact extractor for business emails, phone numbers, and social links."""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    atomic_write_text,
    csv_safe_cell,
    read_safe_local_bytes,
    safe_fetch_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_REGEX = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}")

SOCIAL_DOMAINS = {
    "linkedin.com": "linkedin",
    "twitter.com": "twitter",
    "x.com": "twitter",
    "github.com": "github",
    "facebook.com": "facebook",
    "instagram.com": "instagram",
    "youtube.com": "youtube",
}

_ASSET_EXTENSIONS = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".css",
    ".js",
    ".woff",
    ".woff2",
    ".avif",
    ".ico",
    ".map",
    ".ttf",
    ".eot",
)
_ARABIC_DIGITS_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_BIDI_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]+")
_ROLE_PREFIXES = {
    "info",
    "sales",
    "support",
    "admin",
    "administrator",
    "contact",
    "billing",
    "hello",
    "office",
    "service",
    "care",
    "hr",
    "jobs",
    "team",
    "press",
}
_NOREPLY_PREFIXES = ("noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "bounce")


def _extract_from_html(html_content: str, base_url: str = "") -> Dict[str, Any]:
    """Parse raw HTML and extract emails (classified by personal/role), phones, and social links."""
    cleaned = re.sub(r"<script.*?</script>", "", html_content, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<style.*?</style>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    decoded_text = html.unescape(cleaned)

    raw_emails = set(EMAIL_REGEX.findall(decoded_text))
    href_matches = re.findall(r'href=[\'"]([^\'"]+)[\'"]', html_content, flags=re.IGNORECASE)
    for href in href_matches:
        href_dec = html.unescape(href.strip())
        if href_dec.lower().startswith("mailto:"):
            addr_part = urllib.parse.unquote(href_dec[7:].split("?", 1)[0]).strip()
            for candidate in EMAIL_REGEX.findall(addr_part):
                raw_emails.add(candidate)

    valid_emails = set()
    ignored_noreply = set()
    for candidate in raw_emails:
        e_low = candidate.strip(".").lower()
        if len(e_low) >= 80 or e_low.endswith(_ASSET_EXTENSIONS):
            continue
        local_part, _, dom_part = e_low.partition("@")
        if not local_part or "." not in dom_part or ".." in dom_part:
            continue
        tld = dom_part.rsplit(".", 1)[-1]
        if not ((tld.isalpha() and len(tld) >= 2) or (tld.startswith("xn--") and len(tld) > 4)):
            continue
        if local_part.startswith(_NOREPLY_PREFIXES):
            ignored_noreply.add(e_low)
            continue
        valid_emails.add(e_low)

    role_emails = sorted(e for e in valid_emails if e.split("@", 1)[0] in _ROLE_PREFIXES)
    personal_emails = sorted(e for e in valid_emails if e not in role_emails)
    domains = sorted({e.split("@", 1)[1] for e in valid_emails})

    phone_text = _BIDI_ZERO_WIDTH_RE.sub("", decoded_text).translate(_ARABIC_DIGITS_TRANS)
    raw_phones = set(PHONE_REGEX.findall(phone_text))
    valid_phones = {p.strip() for p in raw_phones if len(re.sub(r"\D", "", p)) >= 8}

    social_links: Dict[str, List[str]] = {name: [] for name in set(SOCIAL_DOMAINS.values())}
    for href in href_matches:
        href_clean = html.unescape(href.strip())
        if not href_clean or href_clean.lower().startswith("mailto:"):
            continue
        full_url = urllib.parse.urljoin(base_url, href_clean) if base_url else href_clean
        parsed_social = urllib.parse.urlparse(full_url)
        if parsed_social.scheme.lower() not in ("http", "https"):
            continue
        social_host = (parsed_social.hostname or "").rstrip(".").lower()
        if not social_host:
            continue
        for domain, platform_name in SOCIAL_DOMAINS.items():
            if social_host == domain or social_host.endswith(f".{domain}"):
                safe_social = sanitize_url_and_ips(full_url)
                if safe_social not in social_links[platform_name]:
                    social_links[platform_name].append(safe_social)

    filtered_social = {k: v for k, v in social_links.items() if v}

    return {
        "emails": sorted(valid_emails),
        "personal_emails": personal_emails,
        "role_emails": role_emails,
        "ignored_noreply": sorted(ignored_noreply),
        "domains": domains,
        "phones": sorted(valid_phones),
        "social_profiles": filtered_social,
    }


def _export_leads_csv(csv_path: str, extracted: Dict[str, Any], target_label: str) -> None:
    """Export extracted lead emails to UTF-8-SIG Excel-safe CSV with formula neutralization."""
    validate_safe_output_path(csv_path, label="csv_output_path")
    role_set = set(extracted["role_emails"])
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["email", "domain", "lead_type", "source"])
    for email_addr in extracted["emails"]:
        domain = email_addr.split("@", 1)[1]
        lead_type = "role" if email_addr in role_set else "personal"
        writer.writerow([
            csv_safe_cell(email_addr),
            csv_safe_cell(domain),
            lead_type,
            csv_safe_cell(target_label),
        ])
    atomic_write_text(csv_path, buf.getvalue(), encoding="utf-8-sig", newline="")


def execute_lead_contact_extractor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    csv_output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Extract business contact details from SSRF-guarded web URL or local HTML file."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")
    if csv_output_path is not None:
        validate_safe_output_path(csv_output_path, label="csv_output_path")
    html_content = ""
    base_url = ""
    file_mode = is_file or os.path.isfile(target)

    if file_mode:
        html_content = read_safe_local_bytes(target, label="local file target").decode("utf-8", errors="replace")
    else:
        raw_bytes = safe_fetch_bytes(
            target,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        )
        html_content = raw_bytes.decode("utf-8", errors="replace")
        base_url = target

    extracted = _extract_from_html(html_content, base_url=base_url)
    safe_target = sanitize_url_and_ips(target)

    result = {
        "status": "success",
        "target": safe_target,
        "is_file": file_mode,
        "email_count": len(extracted["emails"]),
        "personal_email_count": len(extracted["personal_emails"]),
        "role_email_count": len(extracted["role_emails"]),
        "phone_count": len(extracted["phones"]),
        "social_profile_count": sum(len(v) for v in extracted["social_profiles"].values()),
        "data": extracted,
    }

    if output_path:
        atomic_write_text(
            output_path,
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding="utf-8",
            newline="",
        )

    if csv_output_path:
        _export_leads_csv(csv_output_path, extracted, safe_target)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Web lead contact extractor for business emails, phones, and social links."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--output", "-o", help="Path to write JSON output")
    parser.add_argument("--csv", help="Optional path to export Excel-safe UTF-8-SIG lead CSV")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_lead_contact_extractor(
            target=args.target,
            is_file=args.file,
            output_path=args.output,
            csv_output_path=args.csv,
        )
        print(
            f"Extracted {res['email_count']} emails "
            f"({res['personal_email_count']} personal / {res['role_email_count']} role), "
            f"{res['phone_count']} phones, {res['social_profile_count']} social links from {res['target']}"
        )
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
