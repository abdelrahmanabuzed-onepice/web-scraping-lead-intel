"""On-page SEO metadata auditor and search readiness health evaluation engine."""

import argparse
import json
import os
import re
import sys
import urllib.parse
from typing import Any, Dict, List, Optional


def _audit_seo_metadata(html: str) -> Dict[str, Any]:
    """Inspect SEO critical HTML tags, lengths, and OpenGraph definitions."""
    # Title
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    title = title_match.group(1).strip() if title_match else ""

    # Meta tags extraction
    meta_tags = re.findall(r"<meta\s+([^>]+)>", html, flags=re.IGNORECASE)
    metas: Dict[str, str] = {}
    og_tags: Dict[str, str] = {}
    twitter_tags: Dict[str, str] = {}

    for tag in meta_tags:
        name_match = re.search(r'(?:name|property)=[\'"]([^\'"]+)[\'"]', tag, flags=re.IGNORECASE)
        content_match = re.search(r'content=[\'"]([^\'"]*)[\'"]', tag, flags=re.IGNORECASE)
        if name_match and content_match:
            k = name_match.group(1).lower().strip()
            v = content_match.group(1).strip()
            if k.startswith("og:"):
                og_tags[k] = v
            elif k.startswith("twitter:"):
                twitter_tags[k] = v
            else:
                metas[k] = v

    # Canonical
    canon_match = re.search(r'<link[^>]+rel=[\'"]canonical[\'"][^>]+href=[\'"]([^\'"]+)[\'"]', html, flags=re.IGNORECASE)
    if not canon_match:
        canon_match = re.search(r'<link[^>]+href=[\'"]([^\'"]+)[\'"][^>]+rel=[\'"]canonical[\'"]', html, flags=re.IGNORECASE)
    canonical = canon_match.group(1).strip() if canon_match else ""

    # Headings
    h1_count = len(re.findall(r"<h1[^>]*>.*?</h1>", html, flags=re.IGNORECASE | re.DOTALL))
    h2_count = len(re.findall(r"<h2[^>]*>.*?</h2>", html, flags=re.IGNORECASE | re.DOTALL))

    # Images missing alt tags
    img_tags = re.findall(r"<img\s+([^>]+)>", html, flags=re.IGNORECASE)
    imgs_without_alt = sum(1 for img in img_tags if "alt=" not in img.lower())

    # Score calculation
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

    if h1_count == 0:
        score -= 15
        issues.append("Missing H1 heading tag")
    elif h1_count > 1:
        score -= 5
        issues.append(f"Multiple H1 tags detected ({h1_count})")

    if not og_tags:
        score -= 10
        issues.append("Missing OpenGraph (og:*) metadata")

    if imgs_without_alt > 0:
        score -= min(15, imgs_without_alt * 3)
        issues.append(f"{imgs_without_alt} images missing alt text attributes")

    return {
        "score": max(0, score),
        "issues": issues,
        "title": title,
        "title_length": len(title),
        "description": description,
        "description_length": len(description),
        "canonical": canonical,
        "h1_count": h1_count,
        "h2_count": h2_count,
        "total_images": len(img_tags),
        "images_missing_alt": imgs_without_alt,
        "opengraph_tags": og_tags,
        "twitter_tags": twitter_tags,
    }


def execute_meta_seo_auditor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate on-page technical SEO elements from URL or HTML file.

    Args:
        target: Target URL or HTML file.
        is_file: Treat target as local filesystem path.
        output_path: Optional destination to write JSON audit report.

    Returns:
        Structured audit report with overall health score.
    """
    if is_file or os.path.isfile(target):
        if not os.path.isfile(target):
            raise FileNotFoundError(f"Local file not found: {target}")
        with open(target, mode="r", encoding="utf-8", errors="replace") as f:
            html_text = f.read()
    else:
        import urllib.request
        req = urllib.request.Request(
            target,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html_text = resp.read().decode("utf-8", errors="replace")

    audit_data = _audit_seo_metadata(html_text)

    result = {
        "status": "success",
        "target": target,
        "audit": audit_data,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="On-page SEO metadata auditor and search readiness health evaluation engine."
    )
    parser.add_argument("--target", "-t", required=True, help="Web URL or local HTML file path")
    parser.add_argument("--file", "-f", action="store_true", help="Explicitly treat target as a local file")
    parser.add_argument("--output", "-o", help="Path to write JSON audit report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_meta_seo_auditor(
            target=args.target,
            is_file=args.file,
            output_path=args.output,
        )
        audit = res["audit"]
        print(f"SEO Health Score: {audit['score']}/100 ({len(audit['issues'])} issues detected)")
        for iss in audit["issues"]:
            print(f"  - {iss}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
