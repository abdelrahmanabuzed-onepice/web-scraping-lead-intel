"""On-page SEO metadata auditor and search readiness health evaluation engine."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    atomic_write_text,
    read_safe_local_bytes,
    safe_fetch_bytes,
    sanitize_url_and_ips,
    validate_external_http_url,
    validate_safe_output_path,
)


def _extract_jsonld_claims(node: Any) -> List[str]:
    """Collect visible entity name claims from JSON-LD objects for page mirroring checks."""
    claims: List[str] = []
    if isinstance(node, dict):
        name_val = node.get("name")
        if isinstance(name_val, str) and len(name_val.strip()) >= 3:
            claims.append(name_val.strip())
        for val in node.values():
            if isinstance(val, (dict, list)):
                claims.extend(_extract_jsonld_claims(val))
    elif isinstance(node, list):
        for item in node:
            claims.extend(_extract_jsonld_claims(item))
    return claims


def _extract_jsonld_types(node: Any) -> List[str]:
    """Recursively collect JSON-LD @type names including @graph entries."""
    found: List[str] = []
    if isinstance(node, dict):
        t_val = node.get("@type")
        if isinstance(t_val, str) and t_val.strip():
            found.append(t_val.strip())
        elif isinstance(t_val, list):
            for item in t_val:
                if isinstance(item, str) and item.strip():
                    found.append(item.strip())
        for val in node.values():
            if isinstance(val, (dict, list)):
                found.extend(_extract_jsonld_types(val))
    elif isinstance(node, list):
        for item in node:
            found.extend(_extract_jsonld_types(item))
    return found


def _detect_heading_skips(html: str) -> List[str]:
    """Detect skipped heading hierarchy transitions such as H1 followed directly by H3."""
    levels = [
        int(m.group(1))
        for m in re.finditer(r"<h([1-6])\b[^>]*>", html, flags=re.IGNORECASE)
    ]
    skips: List[str] = []
    for prev, curr in zip(levels, levels[1:]):
        if curr > prev + 1:
            skips.append(f"h{prev}->h{curr}")
    return skips


def _audit_seo_metadata(html: str) -> Dict[str, Any]:
    """Inspect SEO critical HTML tags, JSON-LD, language/RTL readiness, and security posture."""
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    title = html_lib.unescape(title_match.group(1).strip()) if title_match else ""

    html_open_match = re.search(r"<html\b([^>]*)>", html, flags=re.IGNORECASE)
    html_attrs = html_open_match.group(1) if html_open_match else ""
    lang_match = re.search(r'\blang\s*=\s*[\'"]([^\'"]+)[\'"]', html_attrs, flags=re.IGNORECASE)
    dir_match = re.search(r'\bdir\s*=\s*[\'"]([^\'"]+)[\'"]', html_attrs, flags=re.IGNORECASE)
    html_lang = lang_match.group(1).strip() if lang_match else ""
    html_dir = dir_match.group(1).strip().lower() if dir_match else ""

    meta_tags = re.findall(r"<meta\s+([^>]+)>", html, flags=re.IGNORECASE)
    metas: Dict[str, str] = {}
    og_tags: Dict[str, str] = {}
    twitter_tags: Dict[str, str] = {}

    for tag in meta_tags:
        name_match = re.search(r'(?:^|\s)(?:name|property)\s*=\s*[\'"]([^\'"]+)[\'"]', tag, flags=re.IGNORECASE)
        content_match = re.search(r'(?:^|\s)content\s*=\s*[\'"]([^\'"]*)[\'"]', tag, flags=re.IGNORECASE)
        if name_match and content_match:
            k = name_match.group(1).lower().strip()
            v = html_lib.unescape(content_match.group(1).strip())
            if k.startswith("og:"):
                og_tags[k] = v
            elif k.startswith("twitter:"):
                twitter_tags[k] = v
            else:
                metas[k] = v

    canonical_links = re.findall(r"<link\b[^>]*\brel\s*=\s*['\"]canonical['\"][^>]*>", html, flags=re.IGNORECASE)
    canonical_count = len(canonical_links)
    canon_match = re.search(r'<link[^>]+rel\s*=\s*[\'"]canonical[\'"][^>]+href\s*=\s*[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE)
    if not canon_match:
        canon_match = re.search(r'<link[^>]+href\s*=\s*[\'"]([^\'"]+)[\'"][^>]+rel\s*=\s*[\'"]canonical[\'"]', html, flags=re.IGNORECASE)
    canonical = html_lib.unescape(canon_match.group(1).strip()) if canon_match else ""

    hreflang_links: List[Dict[str, str]] = []
    for link_attrs in re.findall(r"<link\b([^>]+)>", html, flags=re.IGNORECASE):
        if re.search(r'(?:^|\s)rel\s*=\s*[\'"]alternate[\'"]', link_attrs, flags=re.IGNORECASE):
            hl_match = re.search(r'(?:^|\s)hreflang\s*=\s*[\'"]([^\'"]+)[\'"]', link_attrs, flags=re.IGNORECASE)
            hr_match = re.search(r'(?:^|\s)href\s*=\s*[\'"]([^\'"]+)[\'"]', link_attrs, flags=re.IGNORECASE)
            if hl_match and hr_match:
                hreflang_links.append({
                    "hreflang": hl_match.group(1).strip().lower(),
                    "href": html_lib.unescape(hr_match.group(1).strip()),
                })

    h1_bodies = re.findall(r"<h1[^>]*>(.*?)</h1>", html, flags=re.IGNORECASE | re.DOTALL)
    h1_count = sum(1 for body in h1_bodies if re.sub(r"<[^>]+>", "", html_lib.unescape(body)).strip())
    h2_count = len(re.findall(r"<h2[^>]*>.*?</h2>", html, flags=re.IGNORECASE | re.DOTALL))
    heading_skips = _detect_heading_skips(html)

    img_tags = re.findall(r"<img\s+([^>]+)>", html, flags=re.IGNORECASE)
    imgs_without_alt = sum(1 for img in img_tags if not re.search(r'(?:^|\s)alt\s*=', img, flags=re.IGNORECASE))

    json_ld_blocks = re.findall(
        r'<script[^>]+type=[\'"]application/ld\+json[\'"][^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    json_ld_types: List[str] = []
    json_ld_claims: List[str] = []
    json_ld_invalid_count = 0
    for block in json_ld_blocks:
        raw_json = block.strip()
        if not raw_json:
            json_ld_invalid_count += 1
            continue
        try:
            parsed_ld = json.loads(raw_json)
            json_ld_types.extend(_extract_jsonld_types(parsed_ld))
            json_ld_claims.extend(_extract_jsonld_claims(parsed_ld))
        except json.JSONDecodeError:
            json_ld_invalid_count += 1

    visible_html = re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    visible_text_norm = re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", visible_html))).lower()
    json_ld_unmirrored: List[str] = []
    seen_claims = set()
    for claim in json_ld_claims:
        key = claim.lower()
        if key not in seen_claims:
            seen_claims.add(key)
            if re.sub(r"\s+", " ", key) not in visible_text_norm:
                json_ld_unmirrored.append(claim)

    unsafe_blank_links = 0
    for a_match in re.finditer(r"<a\s+([^>]+)>", html, flags=re.IGNORECASE):
        attrs = a_match.group(1).lower()
        if re.search(r'\btarget\s*=\s*[\'"]?_blank\b', attrs) and not re.search(
            r'\brel\s*=\s*[\'"][^\'"]*\b(?:noopener|noreferrer)\b', attrs
        ):
            unsafe_blank_links += 1

    viewport_present = "viewport" in metas
    robots_directive = metas.get("robots", "")

    score = 100
    issues: List[str] = []

    if not title:
        score -= 25
        issues.append("Missing <title> tag")
    elif len(title) < 20 or len(title) > 70:
        score -= 10
        issues.append(f"Suboptimal title length ({len(title)} chars; recommended: 20-70)")

    description = metas.get("description", "")
    if not description:
        score -= 20
        issues.append("Missing meta description")
    elif len(description) < 50 or len(description) > 160:
        score -= 5
        issues.append(f"Suboptimal meta description length ({len(description)} chars; recommended: 50-160)")

    if not canonical:
        score -= 10
        issues.append("Missing rel=canonical link")
    elif not canonical.lower().startswith(("http://", "https://")):
        score -= 5
        issues.append("Canonical link should be an absolute http(s) URL")
    if canonical_count > 1:
        score -= 8
        issues.append(f"Duplicate rel=canonical links detected ({canonical_count}); keep one canonical URL")

    if h1_count == 0:
        score -= 15
        issues.append("Missing H1 heading tag")
    elif h1_count > 1:
        score -= 5
        issues.append(f"Multiple H1 tags detected ({h1_count})")

    if heading_skips:
        score -= 5
        issues.append(f"Skipped heading hierarchy levels: {', '.join(heading_skips)}")

    if not og_tags:
        score -= 10
        issues.append("Missing OpenGraph (og:*) metadata")

    if imgs_without_alt > 0:
        score -= min(15, imgs_without_alt * 3)
        issues.append(f"{imgs_without_alt} images missing alt text attributes")

    if not html_lang:
        score -= 3
        issues.append("Missing lang attribute on <html> element")
    elif html_lang.lower().split("-", 1)[0] == "ar" and html_dir != "rtl":
        score -= 3
        issues.append(f"Arabic language page (lang='{html_lang}') missing dir='rtl' on <html> element")

    if not viewport_present:
        score -= 3
        issues.append("Missing mobile viewport meta tag")

    if json_ld_invalid_count > 0:
        score -= 8
        issues.append(f"{json_ld_invalid_count} invalid application/ld+json block(s) detected")

    if json_ld_unmirrored:
        score -= 5
        issues.append(
            f"JSON-LD claim(s) not mirrored visibly in page HTML: {', '.join(json_ld_unmirrored[:5])}"
        )

    if "noindex" in robots_directive.lower():
        issues.append("Meta robots contains 'noindex' directive blocking search indexing")

    if unsafe_blank_links > 0:
        score -= 3
        issues.append(f"{unsafe_blank_links} target=\"_blank\" link(s) missing rel=\"noopener\"")

    return {
        "score": max(0, score),
        "issues": issues,
        "title": title,
        "title_length": len(title),
        "description": description,
        "description_length": len(description),
        "canonical": canonical,
        "canonical_count": canonical_count,
        "hreflang_links": hreflang_links,
        "html_lang": html_lang,
        "html_dir": html_dir,
        "viewport_present": viewport_present,
        "robots_directive": robots_directive,
        "h1_count": h1_count,
        "h2_count": h2_count,
        "heading_skips": heading_skips,
        "json_ld_types": json_ld_types,
        "json_ld_invalid_count": json_ld_invalid_count,
        "json_ld_unmirrored": json_ld_unmirrored,
        "unsafe_blank_links": unsafe_blank_links,
        "total_images": len(img_tags),
        "images_missing_alt": imgs_without_alt,
        "opengraph_tags": og_tags,
        "twitter_tags": twitter_tags,
    }


def execute_meta_seo_auditor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Evaluate on-page technical SEO elements from URL or HTML file."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")
    if is_file or ("://" not in target and os.path.lexists(target)):
        html_text = read_safe_local_bytes(target, label="local file").decode("utf-8", errors="replace")
        safe_target = sanitize_url_and_ips(target)
    else:
        validated_url = validate_external_http_url(target, allow_internal=allow_internal)
        html_text = safe_fetch_bytes(
            validated_url,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        ).decode("utf-8", errors="replace")
        safe_target = sanitize_url_and_ips(validated_url)

    audit_data = _audit_seo_metadata(html_text)

    result = {
        "status": "success",
        "target": safe_target,
        "audit": audit_data,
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
        description="On-page SEO metadata auditor and search readiness health evaluation engine."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--allow-internal", action="store_true", help="Allow scanning localhost/private targets.")
    parser.add_argument("--output", "-o", help="Path to write JSON audit report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point for standalone execution."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_meta_seo_auditor(
            target=args.target,
            is_file=args.file,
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
