"""Concurrent batch asset downloader with path traversal containment and SHA-256 verification."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import hmac
import logging
import math
import os
import re
import ssl
import stat
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from web_scraping_lead_intel.tools._privacy import (
    has_control_or_encoded_ctl,
    has_symlink_or_reparse_ancestor,
    is_symlink_or_reparse,
    make_safe_redirect_handler,
    sanitize_url_and_ips,
    validate_external_http_url,
    validate_safe_output_dir,
    validate_safe_output_path,
    verify_open_regular_fd,
)

logger = logging.getLogger(__name__)

_ALLOWED_SCHEMES = {"http", "https", "file"}
_UNSAFE_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WIN_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
})


def _safe_destination_file(url: str, destination_dir: str) -> Path:
    """Resolve a sanitized filename strictly confined inside destination_dir."""
    parsed = urllib.parse.urlparse(url)
    raw_name = urllib.parse.unquote(parsed.path or "").replace("\\", "/").split("/")[-1]
    clean_name = _UNSAFE_FILENAME_RE.sub("_", raw_name).strip(". ")
    if not clean_name or clean_name in {".", ".."}:
        clean_name = "downloaded_asset"
    stem = clean_name.split(".", 1)[0].upper()
    if stem in _WIN_RESERVED_NAMES:
        clean_name = f"_{clean_name}"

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
    safe_url = sanitize_url_and_ips(url if isinstance(url, str) else "")
    if not isinstance(url, str) or has_control_or_encoded_ctl(url):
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

    parsed = urllib.parse.urlparse(url.strip())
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

    request_url = parsed.geturl()
    if scheme in {"http", "https"}:
        try:
            request_url = validate_external_http_url(url, allow_internal=allow_internal)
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
        target_file = _safe_destination_file(request_url, destination_dir)
        validate_safe_output_path(str(target_file), label="asset destination file")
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

    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        return {
            "url": safe_url,
            "filename": "",
            "path": "",
            "bytes_downloaded": 0,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": "timeout must be a positive finite number.",
        }

    target_path = str(target_file)
    filename = target_file.name
    existing_bytes = target_file.stat().st_size if target_file.exists() else 0

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"}
    if existing_bytes > 0 and parsed.scheme.lower() in {"http", "https"}:
        headers["Range"] = f"bytes={existing_bytes}-"

    req = urllib.request.Request(request_url, headers=headers)
    ssl_ctx = ssl.create_default_context() if scheme == "https" else None

    try:
        if scheme == "file":
            if parsed.netloc and parsed.netloc.lower() != "localhost":
                raise ValueError("Remote UNC/host file:// URLs are blocked to prevent SMB credential leakage.")
            local_src = urllib.request.url2pathname(parsed.path or "")
            if local_src.startswith("\\\\"):
                raise ValueError("UNC network file:// paths are blocked to prevent SMB credential leakage.")
            if is_symlink_or_reparse(local_src) or has_symlink_or_reparse_ancestor(local_src):
                raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse file source: {local_src}"))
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
            max_download_bytes = 50 * 1024 * 1024
            written = existing_bytes if status == 206 else 0
            try:
                if is_symlink_or_reparse(target_path) or has_symlink_or_reparse_ancestor(target_path):
                    raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse asset destination: {target_path}"))
                with open(target_path, mode) as out_f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > max_download_bytes:
                            raise ValueError(f"Asset exceeds maximum download cap ({max_download_bytes} bytes).")
                        out_f.write(chunk)
            except BaseException:
                if mode == "wb" and os.path.exists(target_path):
                    try:
                        os.unlink(target_path)
                    except OSError:
                        pass
                raise

        sha256 = hashlib.sha256()
        if is_symlink_or_reparse(target_path) or has_symlink_or_reparse_ancestor(target_path):
            raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse asset destination: {target_path}"))
        pre_hash_stat = os.lstat(target_path)
        pre_mode = getattr(pre_hash_stat, "st_mode", 0)
        if pre_mode and not stat.S_ISREG(pre_mode):
            raise ValueError(sanitize_url_and_ips(f"Refusing non-regular downloaded asset: {target_path}"))
        with open(target_path, "rb") as f:
            verify_open_regular_fd(f, pre_hash_stat, target_path, label="downloaded asset")
            for b in iter(lambda: f.read(65536), b""):
                sha256.update(b)
        actual_hash = sha256.hexdigest()

        hash_verified = True
        if expected_hash:
            hash_verified = hmac.compare_digest(actual_hash.lower(), expected_hash.lower())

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
    if not isinstance(urls, (list, tuple)):
        raise ValueError("urls must be a list or tuple of URLs.")
    validate_safe_output_dir(destination_dir, label="destination directory")
    expected_hashes = expected_hashes or {}

    results: List[Dict[str, Any]] = []
    workers = min(max(1, 1 if isinstance(max_workers, bool) else int(max_workers)), 32)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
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
