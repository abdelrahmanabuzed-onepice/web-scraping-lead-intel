"""Concurrent batch asset downloader with path traversal containment and SHA-256 verification."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import logging
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    make_safe_redirect_handler,
    sanitize_url_and_ips,
    validate_external_http_url,
)

logger = logging.getLogger(__name__)

_ALLOWED_SCHEMES = {"http", "https", "file"}
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def _safe_destination_file(url: str, destination_dir: str) -> Path:
    """Resolve a sanitized filename strictly confined inside destination_dir."""
    parsed = urllib.parse.urlparse(url)
    raw_name = urllib.parse.unquote(parsed.path or "").replace("\\", "/").split("/")[-1]
    clean_name = _UNSAFE_FILENAME_RE.sub("_", raw_name).strip(". ")
    if not clean_name or clean_name in {".", ".."}:
        clean_name = "downloaded_asset"

    dest_root = Path(destination_dir).resolve()
    candidate = (dest_root / clean_name).resolve()
    if candidate.parent != dest_root:
        raise ValueError(f"Unsafe filename resolves outside destination directory: {clean_name}")
    return candidate


def _download_asset(
    url: str,
    destination_dir: str,
    expected_hash: Optional[str] = None,
    timeout: int = 20,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Download single asset URL to directory with scheme, containment, and hash checks."""
    safe_url = sanitize_url_and_ips(url)
    low_url = (url or "").lower()
    if any(ch in url for ch in ("\r", "\n", "\x00")) or "%0d" in low_url or "%0a" in low_url or "%00" in low_url:
        return {
            "url": safe_url,
            "filename": "",
            "path": "",
            "bytes_downloaded": 0,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": "Unsafe control character in URL.",
        }

    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        return {
            "url": safe_url,
            "filename": "",
            "path": "",
            "bytes_downloaded": 0,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": f"Unsupported or unsafe URL scheme: {parsed.scheme}",
        }

    if scheme in {"http", "https"}:
        try:
            validate_external_http_url(url, allow_internal=allow_internal)
        except ValueError as exc:
            return {
                "url": safe_url,
                "filename": "",
                "path": "",
                "bytes_downloaded": 0,
                "sha256": None,
                "verified": False,
                "status": "failed",
                "error": sanitize_url_and_ips(str(exc)),
            }

    try:
        target_file = _safe_destination_file(url, destination_dir)
    except ValueError as exc:
        return {
            "url": safe_url,
            "filename": "",
            "path": "",
            "bytes_downloaded": 0,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": str(exc),
        }

    target_path = str(target_file)
    filename = target_file.name
    existing_bytes = target_file.stat().st_size if target_file.exists() else 0

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"}
    if existing_bytes > 0 and parsed.scheme.lower() in {"http", "https"}:
        headers["Range"] = f"bytes={existing_bytes}-"

    req = urllib.request.Request(url, headers=headers)
    ssl_ctx = ssl.create_default_context() if scheme == "https" else None

    try:
        if scheme in {"http", "https"}:
            opener = urllib.request.build_opener(
                make_safe_redirect_handler(allow_internal=allow_internal),
                urllib.request.HTTPSHandler(context=ssl_ctx),
            )
            cm = opener.open(req, timeout=timeout)
        else:
            cm = urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx)
        with cm as resp:
            status = resp.getcode()
            mode = "ab" if status == 206 else "wb"
            with open(target_path, mode) as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)

        sha256 = hashlib.sha256()
        with open(target_path, "rb") as f:
            for b in iter(lambda: f.read(65536), b""):
                sha256.update(b)
        actual_hash = sha256.hexdigest()

        hash_verified = True
        if expected_hash:
            hash_verified = actual_hash.lower() == expected_hash.lower()

        return {
            "url": safe_url,
            "filename": filename,
            "path": sanitize_url_and_ips(target_path),
            "bytes_downloaded": os.path.getsize(target_path),
            "sha256": actual_hash,
            "verified": hash_verified,
            "status": "success",
            "error": None if hash_verified else "SHA-256 integrity mismatch",
        }
    except Exception as ex:
        safe_err = sanitize_url_and_ips(str(ex))
        logger.warning("Download failed for %s: %s", safe_url, safe_err)
        return {
            "url": safe_url,
            "filename": filename,
            "path": sanitize_url_and_ips(target_path),
            "bytes_downloaded": existing_bytes,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": safe_err,
        }


def execute_batch_asset_downloader(
    urls: List[str],
    destination_dir: str,
    max_workers: int = 4,
    expected_hashes: Optional[Dict[str, str]] = None,
    timeout: int = 20,
    allow_internal: bool = False,
) -> Dict[str, Any]:
    """Execute concurrent batch download of media assets."""
    os.makedirs(destination_dir, exist_ok=True)
    expected_hashes = expected_hashes or {}

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, max_workers)) as executor:
        future_map = {
            executor.submit(_download_asset, u, destination_dir, expected_hashes.get(u), timeout, allow_internal): u
            for u in urls
        }
        for future in concurrent.futures.as_completed(future_map):
            results.append(future.result())

    successful = [r for r in results if r["status"] == "success" and r["verified"]]
    failed = [r for r in results if r["status"] != "success" or not r["verified"]]

    return {
        "status": "success" if not failed else "partial_failure",
        "destination_directory": sanitize_url_and_ips(destination_dir),
        "total_requested": len(urls),
        "successful_downloads": len(successful),
        "failed_downloads": len(failed),
        "results": results,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Concurrent batch asset downloader with SHA-256 integrity verification."
    )
    parser.add_argument("--urls", "-u", nargs="+", required=True, help="List of asset URLs to download")
    parser.add_argument("--output-dir", "-o", required=True, help="Destination directory for downloads")
    parser.add_argument("--workers", "-w", type=int, default=4, help="Concurrent worker count")
    parser.add_argument("--timeout", type=int, default=20, help="Request timeout in seconds")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_batch_asset_downloader(
            urls=args.urls,
            destination_dir=args.output_dir,
            max_workers=args.workers,
            timeout=args.timeout,
        )
        print(
            f"Downloaded {res['successful_downloads']}/{res['total_requested']} assets to "
            f"{res['destination_directory']}"
        )
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
