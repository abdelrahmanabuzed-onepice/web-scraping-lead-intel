"""Shared URL privacy, SSRF validation, path containment, and CSV sanitization helpers."""

from __future__ import annotations

import contextlib
import io
import ipaddress
import math
import os
import re
import socket
import ssl
import stat
import tempfile
from typing import Any, BinaryIO, Iterator, Optional, Tuple
from urllib.parse import urlparse, urlsplit
import urllib.request

_LOCAL_NETS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)

_LOCAL_IPV4_NETS = tuple(net for net in _LOCAL_NETS if isinstance(net, ipaddress.IPv4Network))
_REPARSE_POINT_ATTR = 0x400

_IPV4_RE = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,3}(?:\.\d{1,3}){3})(?!\d|\.\d)")
_IPV6_CORE = r"(?:(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?:\.\d{1,3}){0,3}|::ffff:\d{1,3}(?:\.\d{1,3}){3})(?:%[A-Za-z0-9_.-]+)?"
_BRACKETED_IPV6_RE = re.compile(rf"\[({_IPV6_CORE})\]")
_IPV6_RE = re.compile(rf"(?<![A-Za-z0-9:])({_IPV6_CORE})(?![A-Za-z0-9:])")
_URL_RE = re.compile(r"\b((?:https?|socks4a?|socks5h?|ftp)://[^\s'\"<>()]+)", re.IGNORECASE)
_URL_USERINFO_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{0,15}://)([^/\s@?#]+@)")
_NONNUMERIC_PORT_USERINFO_RE = re.compile(
    r"(?i)(nonnumeric port:\s*['\"]?)((?!\[REDACTED-SECRET\b|\[REDACTED\b)[^/'\"@\s]+@)"
)
_AUTH_HEADER_RE = re.compile(
    r"("
    r"\b(?:Proxy-)?Authorization[\"']?\s*:\s*[\"']?(?:(?:Bearer|Basic|Token|ApiKey|Api-Key)\s+)?"
    r"|\b(?:X-Goog-Api-Key|X-Api-Key|Api-Key|ApiKey|X-Auth-Token|X-CSRF-Token|X-XSRF-Token)[\"']?\s*:\s*[\"']?"
    r"|(?<!-)\bBearer\s+"
    r"|(?<=-)\bBearer\s+(?=(?-i:[A-Za-z0-9._~+/=-]*(?:[\d_~+/=]|[a-z][A-Z]|[A-Z]{2,}[a-z0-9])|[A-Za-z0-9]{12,}))"
    r"|(?<!-)\b(?:Basic|Token|ApiKey|Api-Key)\s+(?=(?-i:[A-Za-z0-9._~+/=-]*(?:[\d_~+/=]|[a-z][A-Z]|[A-Z]{2,}[a-z0-9])|[A-Za-z0-9]{12,}))"
    r")"
    r"(?!(?:Bearer|Basic|Token|ApiKey|Api-Key)\s+\[REDACTED(?:-SECRET)?\b|\[REDACTED(?:-SECRET)?\b)"
    r"([A-Za-z0-9._~+/=-]{4,})",
    re.IGNORECASE,
)
_KV_SECRET_KEYS = (
    r"x[-_]goog[-_]api[-_]key|x[-_]api[-_]key|x[-_]auth[-_]token|x[-_]csrf[-_]token|"
    r"x[-_]xsrf[-_]token|db[-_]?password|proxy[-_]pass(?:word)?|smtp[-_]pass(?:word)?|"
    r"api[-_]?key|apikey|client[_-]?secret|access[_-]?token|refresh[_-]?token|"
    r"auth[_-]?token|session[_-]?token|id[_-]?token|csrf[_-]?token|xsrf[-_]?token|"
    r"csrftoken|secret[_-]?key|private[_-]?key|password|passwd|pwd|secret|token|auth"
)
_KV_SECRET_RE = re.compile(
    r"("
    r"(?:^|(?<=[\s(\[{,;\"'=]))--?(?:" + _KV_SECRET_KEYS + r"|pass)\s*(?:=|\s+)\s*[\"']?"
    r"|(?<![A-Za-z0-9_-])(?:" + _KV_SECRET_KEYS + r")[\"']?\s*[:=]\s*[\"']?"
    r"|(?<=-)(?<!\bnon-)\b(?:" + _KV_SECRET_KEYS
    + r")[\"']?\s*[:=]\s*[\"']?(?=(?-i:[^\s\"'&,;\}\])]*(?:[\d_~+/=]|[a-z][A-Z]|[A-Z]{2,}[a-z0-9])|[A-Za-z0-9]{12,}))"
    r")"
    r"(?!\[REDACTED(?:-SECRET)?\b|(?:Bearer|Basic|Token|ApiKey|Api-Key)\s+\[REDACTED(?:-SECRET)?\b)([^\s'\",;&\]\)}]+)",
    re.IGNORECASE,
)
_TOKEN_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"github_pat_[A-Za-z0-9_]{12,}"
    r"|gh[pousr]_[A-Za-z0-9_]{12,}"
    r"|sk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{12,}"
    r"|AIza[0-9A-Za-z_-]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|SG\.(?:[A-Za-z0-9_-]{12,}(?:\.[A-Za-z0-9_-]+)?|[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,})"
    r"|xox[baprs]-[A-Za-z0-9-]{12,}"
    r"|gsk_[A-Za-z0-9_-]{12,}"
    r"|pplx-[A-Za-z0-9_-]{12,}"
    r"|nvapi-[A-Za-z0-9_-]{12,}"
    r"|hf_[A-Za-z0-9_-]{12,}"
    r"|csk-[A-Za-z0-9_-]{12,}"
    r"|AQ\.[A-Za-z0-9_-]{12,}"
    r")"
)
_LINUX_HOME_PATH_RE = re.compile(
    r"(/home/)(?!(?:<USER>|linuxbrew|\[REDACTED-USER\])(?:/|$|;|,|\]|\}|\)|\"|'|\s))([^/\r\n\s\"';\]},)]+)"
)
_WIN_USER_PATH_RE = re.compile(
    r"([A-Za-z]:[\\/]+Users[\\/]+)(?!Public(?:[\\/]|$|;|,|\]|\}|\)|\"|'|\s)|Default(?:\s+User)?(?:[\\/]|$|;|,|\]|\}|\)|\"|'|\s)|All Users(?:[\\/]|$|;|,|\]|\}|\)|\"|'|\s)|<USER>(?:[\\/]|$|;|,|\]|\}|\)|\"|'|\s)|\[REDACTED-USER\](?:[\\/]|$|;|,|\]|\}|\)|\"|'|\s))([^\\/:*?\"<>|\r\n;\]},)]+)",
    re.IGNORECASE,
)


def _parse_ip_literal(value: str):
    """Parse canonical IPv4/IPv6 or non-canonical hex/dword/octal IPv4 literals."""
    if not isinstance(value, str) or not value:
        return None
    clean = value.strip().strip("[]").rstrip(".").split("%", 1)[0]
    if not clean or any(ch.isspace() for ch in clean):
        return None
    addr = None
    try:
        addr = ipaddress.ip_address(clean)
    except ValueError:
        try:
            addr = ipaddress.IPv4Address(socket.inet_aton(clean))
        except OSError:
            return None
    mapped = getattr(addr, "ipv4_mapped", None)
    return mapped if mapped is not None else addr


def is_local_ip(value: str) -> bool:
    """Return True if value parses as an explicitly allowed local/loopback/unspecified IP."""
    addr = _parse_ip_literal(value)
    if addr is None:
        return False
    if addr.is_unspecified:
        return True
    return any(addr in net for net in _LOCAL_NETS)


def redact_target_ip(target: str) -> str:
    """Mask raw public IP literals while keeping hostnames and local IPs intact."""
    if not isinstance(target, str):
        return "[INVALID]"
    clean = target.strip()
    if clean.startswith("[") and clean.endswith("]"):
        clean = clean[1:-1]
    try:
        ipaddress.ip_address(clean.split("%", 1)[0])
    except ValueError:
        return target
    return target if is_local_ip(clean) else "[REDACTED-IP]"


def _mask_ipv4_literals(text: str) -> str:
    def _sub_ip(match: re.Match[str]) -> str:
        candidate = match.group(1)
        try:
            addr = ipaddress.IPv4Address(candidate)
        except ValueError:
            return candidate
        if addr.is_unspecified or any(addr in net for net in _LOCAL_IPV4_NETS):
            return candidate
        return "[REDACTED-IP]"

    return _IPV4_RE.sub(_sub_ip, text)


def _mask_ipv6_literals(text: str) -> str:
    def _sub_v6(match: re.Match[str]) -> str:
        candidate = match.group(1)
        bare = candidate.split("%", 1)[0]
        if bare.count(":") < 2:
            return match.group(0)
        try:
            addr = ipaddress.IPv6Address(bare)
        except ValueError:
            return match.group(0)
        if is_local_ip(str(addr)):
            return match.group(0)
        return "[REDACTED-IP]"

    cleaned = _BRACKETED_IPV6_RE.sub(_sub_v6, text)
    return _IPV6_RE.sub(_sub_v6, cleaned)


def _sanitize_url_match(match: re.Match[str]) -> str:
    raw_url = match.group(1)
    if "[REDACTED-IP]" in raw_url:
        return _URL_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", raw_url)
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return _URL_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", raw_url)

    scheme = parts.scheme
    host = parts.hostname or ""
    if host.lower() == "redacted-ip" and "[REDACTED-IP]" in raw_url:
        safe_host = "[REDACTED-IP]"
    else:
        safe_host = redact_target_ip(host) if host else ""
    if safe_host and ":" in safe_host and safe_host != "[REDACTED-IP]":
        safe_host = f"[{safe_host}]"

    netloc = ""
    if safe_host:
        prefix = "[REDACTED-SECRET]@" if (parts.username or parts.password) else ""
        try:
            port_str = f":{parts.port}" if parts.port is not None else ""
        except ValueError:
            port_str = ""
        netloc = f"{prefix}{safe_host}{port_str}"
    elif parts.netloc:
        netloc = _URL_USERINFO_RE.sub("[REDACTED-SECRET]@", parts.netloc)

    out = f"{scheme}://{netloc}{parts.path}"
    if parts.query:
        out += f"?{parts.query}"
    if parts.fragment:
        out += f"#{parts.fragment}"
    return out


def sanitize_url_and_ips(text: str) -> str:
    """Scrub URL userinfo credentials, API tokens, Windows user paths, and public IPs."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    if not text:
        return text
    cleaned = _URL_RE.sub(_sanitize_url_match, text)
    cleaned = _URL_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", cleaned)
    cleaned = _NONNUMERIC_PORT_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", cleaned)
    cleaned = _AUTH_HEADER_RE.sub(r"\1[REDACTED-SECRET]", cleaned)
    cleaned = _KV_SECRET_RE.sub(r"\1[REDACTED-SECRET]", cleaned)
    cleaned = _TOKEN_PREFIX_RE.sub("[REDACTED-SECRET]", cleaned)
    cleaned = _WIN_USER_PATH_RE.sub(r"\1[REDACTED-USER]", cleaned)
    cleaned = _LINUX_HOME_PATH_RE.sub(r"\1[REDACTED-USER]", cleaned)
    cleaned = _mask_ipv6_literals(cleaned)
    cleaned = _mask_ipv4_literals(cleaned)
    return cleaned


_ALWAYS_BLOCKED_METADATA_HOSTS = frozenset({
    "metadata.google.internal",
    "metadata.goog",
    "metadata.azure.internal",
    "metadata.tencentyun.com",
    "instance-data",
    "metadata",
    "100.100.100.200",
    "168.63.129.16",
    "192.0.0.192",
    "169.254.169.254",
    "fd00:ec2::254",
})
_ALWAYS_BLOCKED_IMDS_NETS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("100.100.100.200/32"),
    ipaddress.ip_network("168.63.129.16/32"),
    ipaddress.ip_network("192.0.0.192/32"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),
    ipaddress.ip_network("::/128"),
)


def _is_always_blocked_imds_ip(ip_str: str) -> bool:
    addr = _parse_ip_literal(ip_str)
    if addr is None:
        return False
    if addr.is_multicast:
        return True
    return any(addr in net for net in _ALWAYS_BLOCKED_IMDS_NETS)


def has_control_or_encoded_ctl(raw: object) -> bool:
    """Return True if *raw* is not a str or contains ASCII C0/DEL or %00/%09/%0a/%0d."""
    if not isinstance(raw, str):
        return True
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return True
    low = raw.lower()
    return any(tok in low for tok in ("%00", "%09", "%0a", "%0d"))


def validate_external_http_url(url: str, allow_internal: bool = False) -> str:
    """Validate HTTP(S) scheme, control chars, port range, and SSRF protection against metadata & internal targets."""
    if not isinstance(url, str):
        raise ValueError("URL must be a string.")
    if has_control_or_encoded_ctl(url):
        raise ValueError("URL must not contain control characters (CR/LF/TAB/NUL).")

    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme '{scheme or 'empty'}'; only http/https allowed.")

    host = (parsed.hostname or "").strip().rstrip(".").lower()
    if not host or any(ch.isspace() for ch in host):
        raise ValueError("URL must contain a valid hostname without whitespace.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid TCP port in URL.") from exc
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("URL port must be between 1 and 65535.")

    # Cloud IMDS, multicast & wildcard/unspecified targets stay blocked even when allow_internal=True
    if host in _ALWAYS_BLOCKED_METADATA_HOSTS or host.endswith(".internal") or _is_always_blocked_imds_ip(host):
        raise ValueError("Blocked cloud metadata/link-local SSRF target under SSRF protection.")

    if not allow_internal:
        if host == "localhost" or host.endswith((".local", ".localhost", ".localdomain", ".onion", ".home.arpa", ".lan", ".arpa")):
            raise ValueError("Blocked internal/local hostname under SSRF protection.")
        if is_local_ip(host):
            raise ValueError("Blocked loopback/private/link-local IP address under SSRF protection.")

    try:
        addr_infos = socket.getaddrinfo(host, port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror:
        addr_infos = []
    for info in addr_infos:
        resolved_ip = str(info[4][0])
        if _is_always_blocked_imds_ip(resolved_ip):
            raise ValueError("Blocked hostname resolving to cloud metadata/link-local IP under SSRF protection.")
        if not allow_internal and is_local_ip(resolved_ip):
            raise ValueError("Blocked hostname resolving to internal/private IP under SSRF protection.")

    return parsed.geturl()


_SENSITIVE_REDIRECT_HEADERS = frozenset({
    "authorization",
    "proxy-authorization",
    "cookie",
    "x-api-key",
    "x-goog-api-key",
    "x-auth-token",
})


def make_safe_redirect_handler(allow_internal: bool = False) -> type[urllib.request.HTTPRedirectHandler]:
    """Return an HTTPRedirectHandler validating each redirect hop and stripping cross-origin credentials."""

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
            validate_external_http_url(newurl, allow_internal=allow_internal)
            new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
            if new_req is not None:
                old_parts = urlsplit(req.full_url)
                new_parts = urlsplit(new_req.full_url)
                if (old_parts.scheme.lower(), old_parts.netloc.lower()) != (new_parts.scheme.lower(), new_parts.netloc.lower()):
                    for hdr_dict in (new_req.headers, new_req.unredirected_hdrs):
                        for key in list(hdr_dict.keys()):
                            if key.lower() in _SENSITIVE_REDIRECT_HEADERS:
                                del hdr_dict[key]
            return new_req

    return _SafeRedirectHandler


_ORIG_URLOPEN = urllib.request.urlopen


def safe_fetch_bytes(
    url: str,
    *,
    headers: Optional[dict[str, str]] = None,
    timeout: float = 15.0,
    allow_internal: bool = False,
    max_bytes: int = 2 * 1024 * 1024,
) -> bytes:
    """Validate URL & redirects against SSRF/IMDS rules and fetch bounded bytes over verified TLS."""
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a positive finite number.")
    validated_url = validate_external_http_url(url, allow_internal=allow_internal)
    req_headers = headers or {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LeadIntel/1.0"}
    req = urllib.request.Request(validated_url, headers=req_headers)
    if urllib.request.urlopen is not _ORIG_URLOPEN:
        cm = urllib.request.urlopen(req, timeout=timeout)
    else:
        ssl_ctx = ssl.create_default_context()
        opener = urllib.request.build_opener(
            make_safe_redirect_handler(allow_internal=allow_internal),
            urllib.request.HTTPSHandler(context=ssl_ctx),
        )
        cm = opener.open(req, timeout=timeout)
    with cm as resp:
        return resp.read(max(1, int(max_bytes)))


def csv_safe_cell(value: object) -> str:
    """Normalize CRLF and neutralize spreadsheet formula injection characters before CSV export."""
    s = "" if value is None else str(value).replace("\r\n", "\n").replace("\r", "\n")
    stripped = s.lstrip(" \t\n\v\f")
    if s and (s[0] in ("=", "+", "-", "@", "\t", "\n", "\v", "\f") or (stripped and stripped[0] in ("=", "+", "-", "@"))):
        return f"'{s}"
    return s


_MAX_LOCAL_HTML_BYTES = 32 * 1024 * 1024
_UNSET = object()


def has_control_chars(value: Any) -> bool:
    """Return True if *value* is not a str or contains C0/DEL control bytes."""
    if not isinstance(value, str):
        return True
    return any(ord(c) < 32 or ord(c) == 127 for c in value)


def is_symlink_or_reparse(path: object) -> bool:
    """Return True if *path* is invalid, unreadable, or a symlink/NTFS junction (ignoring benign cloud-sync tags)."""
    try:
        s = os.fspath(path)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return True
    if not isinstance(s, str) or not s.strip() or has_control_chars(s):
        return True
    try:
        if os.path.islink(s):
            return True
        st = os.lstat(s)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if stat.S_ISLNK(getattr(st, "st_mode", 0)):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & _REPARSE_POINT_ATTR:
        tag = getattr(st, "st_reparse_tag", 0)
        if tag in (0, 0xA0000003, 0xA000000C):
            return True
    return False


def has_symlink_or_reparse_ancestor(path: object) -> bool:
    """Return True if *path* or any ancestor directory is a symlink or NTFS junction/symlink."""
    try:
        raw_path = os.fspath(path)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return True
    if not isinstance(raw_path, str) or not raw_path.strip() or has_control_chars(raw_path):
        return True
    try:
        cur = os.path.abspath(raw_path)
    except (OSError, ValueError):
        return True
    while True:
        if is_symlink_or_reparse(cur):
            return True
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            break
        cur = parent
    return False


def _validate_regular_lstat(
    path: object,
    *,
    label: str = "input file",
    max_bytes: object = _UNSET,
) -> Tuple[str, os.stat_result]:
    if not isinstance(path, str) or not path.strip() or has_control_chars(path):
        raise ValueError(f"Invalid empty or control-character {label}.")
    if has_symlink_or_reparse_ancestor(path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse {label}: {path}"))
    try:
        st = os.lstat(path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(sanitize_url_and_ips(f"Local file not found: {path}")) from exc
    st_mode = getattr(st, "st_mode", 0)
    if st_mode and stat.S_ISDIR(st_mode):
        raise FileNotFoundError(sanitize_url_and_ips(f"Local file not found: {path}"))
    if st_mode and not stat.S_ISREG(st_mode):
        raise ValueError(sanitize_url_and_ips(f"Refusing non-regular {label}: {path}"))
    effective_max = _MAX_LOCAL_HTML_BYTES if max_bytes is _UNSET else max_bytes
    if (
        not isinstance(effective_max, bool)
        and isinstance(effective_max, int)
        and effective_max > 0
        and getattr(st, "st_size", 0) > effective_max
    ):
        raise ValueError(
            sanitize_url_and_ips(f"Local {label} exceeds maximum allowed size ({effective_max} bytes): {path}")
        )
    return path, st


def validate_safe_local_file(
    path: object,
    *,
    label: str = "input file",
    max_bytes: object = _UNSET,
) -> str:
    """Validate local input file exists cleanly without control chars, symlinks, non-regular entries, or excessive size."""
    clean_path, _ = _validate_regular_lstat(path, label=label, max_bytes=max_bytes)
    return clean_path


def verify_open_regular_fd(
    fh: Any,
    pre_stat: Optional[os.stat_result],
    safe_path: str,
    *,
    label: str = "file",
    max_bytes: object = None,
) -> Optional[os.stat_result]:
    """Verify an already-open handle is regular (S_ISREG) and matches *pre_stat* (dev, ino)."""
    fileno_fn = getattr(fh, "fileno", None)
    if not callable(fileno_fn):
        return None
    try:
        fd = fileno_fn()
    except io.UnsupportedOperation:
        return None
    if not isinstance(fd, int) or isinstance(fd, bool):
        return None
    fst = os.fstat(fd)
    fst_mode = getattr(fst, "st_mode", 0)
    if fst_mode and not stat.S_ISREG(fst_mode):
        raise ValueError(sanitize_url_and_ips(f"Refusing non-regular {label}: {safe_path}"))
    if pre_stat is not None:
        pre_ino = getattr(pre_stat, "st_ino", 0)
        fst_ino = getattr(fst, "st_ino", 0)
        pre_dev = getattr(pre_stat, "st_dev", 0)
        fst_dev = getattr(fst, "st_dev", 0)
        if pre_ino and fst_ino and (pre_ino != fst_ino or pre_dev != fst_dev):
            raise ValueError(
                sanitize_url_and_ips(f"Refusing {label} modified concurrently during open: {safe_path}")
            )
    if (
        not isinstance(max_bytes, bool)
        and isinstance(max_bytes, int)
        and max_bytes > 0
        and getattr(fst, "st_size", 0) > max_bytes
    ):
        raise ValueError(
            sanitize_url_and_ips(f"Local {label} exceeds maximum allowed size ({max_bytes} bytes): {safe_path}")
        )
    return fst


def read_safe_local_bytes(
    path: object,
    *,
    label: str = "input file",
    max_bytes: object = _UNSET,
) -> bytes:
    """Validate local input file and read bytes with dual lstat/fstat S_ISREG and TOCTOU size enforcement."""
    safe_path, pre_stat = _validate_regular_lstat(path, label=label, max_bytes=max_bytes)
    effective_max = _MAX_LOCAL_HTML_BYTES if max_bytes is _UNSET else max_bytes
    if has_symlink_or_reparse_ancestor(safe_path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse {label}: {path}"))
    with open(safe_path, "rb") as fh:
        verify_open_regular_fd(fh, pre_stat, safe_path, label=label, max_bytes=effective_max)
        if not isinstance(effective_max, bool) and isinstance(effective_max, int) and effective_max > 0:
            raw = fh.read(effective_max + 1)
            if len(raw) > effective_max:
                raise ValueError(
                    sanitize_url_and_ips(f"Local {label} exceeds maximum allowed size ({effective_max} bytes): {path}")
                )
            return raw
        return fh.read()


def validate_safe_output_path(path: object, *, label: str = "output path") -> str:
    """Reject empty, control-char, or symlink/NTFS-reparse output paths or parents."""
    if not isinstance(path, str) or not path.strip() or any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise ValueError(f"Invalid empty or control-character {label}.")
    if has_symlink_or_reparse_ancestor(path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse {label}: {path}"))
    return path


def validate_safe_output_dir(path: object, *, label: str = "destination directory") -> str:
    """Validate non-empty output directory without symlinks/NTFS junctions and create it."""
    if not isinstance(path, str) or not path.strip() or any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise ValueError(f"Invalid empty or control-character {label}.")
    if has_symlink_or_reparse_ancestor(path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse {label}: {path}"))
    if os.path.exists(path) and not os.path.isdir(path):
        raise ValueError(sanitize_url_and_ips(f"Destination path is a file: {path}"))
    os.makedirs(path, exist_ok=True)
    if has_symlink_or_reparse_ancestor(path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse {label}: {path}"))
    return path


@contextlib.contextmanager
def _atomic_binary_write(output_path: str) -> Iterator[BinaryIO]:
    abs_out = os.path.abspath(output_path)
    parent = os.path.dirname(abs_out) or "."
    os.makedirs(parent, exist_ok=True)
    if has_symlink_or_reparse_ancestor(abs_out):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse parent directory: {parent}"))
    tmp_fd, tmp_name = tempfile.mkstemp(dir=parent, prefix=".leadintel_", suffix=".tmp")
    handle = os.fdopen(tmp_fd, "wb")
    try:
        yield handle
        handle.flush()
        os.fsync(handle.fileno())
        handle.close()
        if is_symlink_or_reparse(abs_out) or has_symlink_or_reparse_ancestor(abs_out):
            raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse output path: {output_path}"))
        os.replace(tmp_name, output_path)
    except BaseException:
        try:
            if not handle.closed:
                handle.close()
        except OSError:
            pass
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_text(output_path: str, content: str, *, encoding: str = "utf-8", newline: Optional[str] = None) -> None:
    """Atomically write text content via a validated sibling temp file."""
    validate_safe_output_path(output_path, label="output path")
    payload = content if newline == "" else content.replace("\n", os.linesep)
    raw = payload.encode(encoding)
    with _atomic_binary_write(output_path) as out_f:
        out_f.write(raw)
