"""Web lead contact extractor for verified business emails, phone numbers, and social links."""

import argparse
import json
import os
import re
import sys
import urllib.parse
from typing import Any, Dict, List, Optional, Set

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


def _extract_from_html(html_content: str, base_url: str = "") -> Dict[str, Any]:
    """Parse raw HTML and extract contacts, email addresses, and social handles."""
    # Strip script and style blocks to avoid false positives
    cleaned = re.sub(r"<script.*?</script>", "", html_content, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<style.*?</style>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)

    # Emails
    raw_emails = set(EMAIL_REGEX.findall(cleaned))
    valid_emails = {
        e.lower() for e in raw_emails
        if not e.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".css", ".js"))
        and len(e) < 80
    }

    # Phones
    raw_phones = set(PHONE_REGEX.findall(cleaned))
    valid_phones = {p.strip() for p in raw_phones if len(re.sub(r"\D", "", p)) >= 8}

    # Social links
    social_links: Dict[str, List[str]] = {name: [] for name in set(SOCIAL_DOMAINS.values())}
    href_matches = re.findall(r'href=[\'"]([^\'"]+)[\'"]', html_content, flags=re.IGNORECASE)

    for href in href_matches:
        full_url = urllib.parse.urljoin(base_url, href) if base_url else href
        for domain, platform in SOCIAL_DOMAINS.items():
            if domain in full_url.lower():
                if full_url not in social_links[platform]:
                    social_links[platform].append(full_url)

    # Filter out empty social platforms
    filtered_social = {k: v for k, v in social_links.items() if v}

    return {
        "emails": sorted(list(valid_emails)),
        "phones": sorted(list(valid_phones)),
        "social_profiles": filtered_social,
    }


def execute_lead_contact_extractor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Extract business contact details from web URL or local HTML file.

    Args:
        target: Target URL or local file path.
        is_file: Treat target as a local filesystem path.
        output_path: Optional path to save extracted JSON contact payload.

    Returns:
        Structured dictionary containing found emails, phones, and profiles.
    """
    html_content = ""
    base_url = ""

    if is_file or os.path.isfile(target):
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Local file target not found: {target}")
        with open(target, mode="r", encoding="utf-8", errors="replace") as f:
            html_content = f.read()
    else:
        # Fetch URL using standard urllib
        import urllib.request
        req = urllib.request.Request(
            target,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html_content = resp.read().decode("utf-8", errors="replace")
        base_url = target

    extracted = _extract_from_html(html_content, base_url=base_url)

    result = {
        "status": "success",
        "target": target,
        "is_file": is_file or os.path.isfile(target),
        "email_count": len(extracted["emails"]),
        "phone_count": len(extracted["phones"]),
        "social_profile_count": sum(len(v) for v in extracted["social_profiles"].values()),
        "data": extracted,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Web lead contact extractor for verified business emails, phones, and social links."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--output", "-o", help="Path to write JSON output")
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
        )
        print(f"Extracted {res['email_count']} emails, {res['phone_count']} phones, {res['social_profile_count']} social links from {res['target']}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
