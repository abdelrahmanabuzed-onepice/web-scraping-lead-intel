"""Schema.org structured data, JSON-LD, and Microdata semantic entity extractor."""

from __future__ import annotations

import argparse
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
    validate_safe_output_path,
)


def _extract_schemas(html_text: str) -> Dict[str, Any]:
    """Parse JSON-LD script tags and Microdata itemscope entities."""
    # JSON-LD extraction
    json_ld_matches = re.findall(
        r'<script[^>]*type=[\'"]application/ld\+json[\'"][^>]*>(.*?)</script>',
        html_text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    json_ld_blocks: List[Any] = []
    for raw_block in json_ld_matches:
        raw_str = raw_block.strip()
        if not raw_str:
            continue
        try:
            parsed = json.loads(raw_str)
            if isinstance(parsed, list):
                json_ld_blocks.extend(parsed)
            else:
                json_ld_blocks.append(parsed)
        except json.JSONDecodeError:
            # Attempt to clean trailing commas
            cleaned = re.sub(r",\s*([\]\}])", r"\1", raw_str)
            try:
                parsed_clean = json.loads(cleaned)
                if isinstance(parsed_clean, list):
                    json_ld_blocks.extend(parsed_clean)
                else:
                    json_ld_blocks.append(parsed_clean)
            except Exception:
                pass

    # Basic Microdata item scope and item properties
    itemscopes = re.findall(r'<[^>]+itemscope[^>]*>', html_text, flags=re.IGNORECASE)
    itemtypes: List[str] = []
    for scope in itemscopes:
        type_match = re.search(r'itemtype=[\'"]([^\'"]+)[\'"]', scope, flags=re.IGNORECASE)
        if type_match:
            itemtypes.append(type_match.group(1).strip())

    itemprops = re.findall(r'itemprop=[\'"]([^\'"]+)[\'"]', html_text, flags=re.IGNORECASE)

    return {
        "json_ld_schemas": json_ld_blocks,
        "json_ld_count": len(json_ld_blocks),
        "microdata_types": list(set(itemtypes)),
        "microdata_properties_count": len(itemprops),
    }


def execute_schema_org_microdata_extractor(
    target: str,
    is_file: bool = False,
    output_path: Optional[str] = None,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Extract structured Schema.org semantic data from SSRF-guarded URL or HTML document."""
    if not isinstance(target, str) or not target.strip():
        raise ValueError("target must be a non-empty string.")
    if output_path is not None:
        validate_safe_output_path(output_path, label="output_path")
    if is_file or os.path.isfile(target):
        html_text = read_safe_local_bytes(target, label="local file").decode("utf-8", errors="replace")
    else:
        raw_bytes = safe_fetch_bytes(
            target,
            timeout=15.0,
            allow_internal=allow_internal,
            max_bytes=2 * 1024 * 1024,
        )
        html_text = raw_bytes.decode("utf-8", errors="replace")

    schema_data = _extract_schemas(html_text)

    result = {
        "status": "success",
        "target": sanitize_url_and_ips(target),
        "data": schema_data,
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
        description="Schema.org structured data, JSON-LD, and Microdata semantic entity extractor."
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
        res = execute_schema_org_microdata_extractor(
            target=args.target,
            is_file=args.file,
            output_path=args.output,
        )
        data = res["data"]
        print(f"Extracted {data['json_ld_count']} JSON-LD entities and {len(data['microdata_types'])} Microdata types")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
