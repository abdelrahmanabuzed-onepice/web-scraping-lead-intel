"""Concurrent batch asset downloader with SHA-256 integrity verification and partial resume."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


def _download_asset(
    url: str,
    destination_dir: str,
    expected_hash: Optional[str] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Download single asset URL to directory with hash verification."""
    parsed = urllib.parse.urlparse(url)
    filename = os.path.basename(parsed.path) or "downloaded_asset"
    target_path = os.path.join(destination_dir, filename)

    existing_bytes = 0
    if os.path.exists(target_path):
        existing_bytes = os.path.getsize(target_path)

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"}
    if existing_bytes > 0:
        headers["Range"] = f"bytes={existing_bytes}-"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.getcode()
            mode = "ab" if status == 206 else "wb"
            with open(target_path, mode) as out_f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out_f.write(chunk)

        # Compute SHA-256
        sha256 = hashlib.sha256()
        with open(target_path, "rb") as f:
            for b in iter(lambda: f.read(65536), b""):
                sha256.update(b)
        actual_hash = sha256.hexdigest()

        hash_verified = True
        if expected_hash:
            hash_verified = actual_hash.lower() == expected_hash.lower()

        return {
            "url": url,
            "filename": filename,
            "path": target_path,
            "bytes_downloaded": os.path.getsize(target_path),
            "sha256": actual_hash,
            "verified": hash_verified,
            "status": "success",
            "error": None,
        }
    except Exception as ex:
        return {
            "url": url,
            "filename": filename,
            "path": target_path,
            "bytes_downloaded": existing_bytes,
            "sha256": None,
            "verified": False,
            "status": "failed",
            "error": str(ex),
        }


def execute_batch_asset_downloader(
    urls: List[str],
    destination_dir: str,
    max_workers: int = 4,
    expected_hashes: Optional[Dict[str, str]] = None,
    timeout: int = 20,
) -> Dict[str, Any]:
    """Execute concurrent batch download of media assets.

    Args:
        urls: List of asset URLs to retrieve.
        destination_dir: Target directory for file storage.
        max_workers: Concurrency worker thread count.
        expected_hashes: Optional mapping from URL to expected SHA-256 hash.
        timeout: Socket timeout seconds.

    Returns:
        Structured batch execution report.
    """
    os.makedirs(destination_dir, exist_ok=True)
    expected_hashes = expected_hashes or {}

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(_download_asset, u, destination_dir, expected_hashes.get(u), timeout): u
            for u in urls
        }
        for future in concurrent.futures.as_completed(future_map):
            results.append(future.result())

    successful = [r for r in results if r["status"] == "success" and r["verified"]]
    failed = [r for r in results if r["status"] != "success" or not r["verified"]]

    return {
        "status": "success" if not failed else "partial_failure",
        "destination_directory": destination_dir,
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
        print(f"Downloaded {res['successful_downloads']}/{res['total_requested']} assets to {res['destination_directory']}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
