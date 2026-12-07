"""Shared URL privacy, SSRF validation, path containment, and CSV sanitization helpers."""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
from urllib.parse import urlparse, urlsplit
import urllib.request

_LOCAL_NETS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)

_IPV4_RE = re.compile(r"(?<!\d)(?<!\d\.)(\d{1,3}(?:\.\d{1,3}){3})(?!\d|\.\d)")
_IPV6_RE = re.compile(
    r"(?<![A-Za-z0-9:])"
    r"((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?:\.\d{1,3}){0,3}|::ffff:\d{1,3}(?:\.\d{1,3}){3})"
    r"(?![A-Za-z0-9:])"
)
_URL_RE = re.compile(r"\b((?:https?|socks4a?|socks5h?|ftp)://[^\s'\"<>]+)", re.IGNORECASE)
_URL_USERINFO_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{0,15}://)([^/\s@?#]+@)")
_AUTH_HEADER_RE = re.compile(
    r"("
    r"\b(?:Proxy-)?Authorization[\"']?\s*:\s*[\"']?(?:(?:Bearer|Basic|Token|ApiKey|Api-Key)\s+)?"
    r"|\b(?:X-Goog-Api-Key|X-Api-Key|Api-Key)[\"']?\s*:\s*[\"']?"
    r"|\bBearer\s+"
    r"|\b(?:Basic|Token)\s+(?=(?-i:[A-Za-z0-9._~+/=-]*(?:[\d_~+/=-]|[a-z][A-Z]|[A-Z]{2,}[a-z0-9])|[A-Za-z0-9]{12,}))"
    r")"
    r"(?!(?:Bearer|Basic|Token|ApiKey|Api-Key)\s+\[REDACTED\b|\[REDACTED\b)"
    r"([A-Za-z0-9._~+/=-]{4,})",
    re.IGNORECASE,
)
_KV_SECRET_RE = re.compile(
    r"("
    r"--(?:x[-_]goog[-_]api[-_]key|x[-_]api[-_]key|api[-_]?key|apikey|client[_-]?secret|access[_-]?token|refresh[_-]?token|auth[_-]?token|secret[_-]?key|private[_-]?key|password|passwd|pwd|secret|token|auth)\s*(?:=|\s+)\s*[\"']?"
    r"|\b(?:x[-_]goog[-_]api[-_]key|x[-_]api[-_]key|api[-_]?key|apikey|client[_-]?secret|access[_-]?token|refresh[_-]?token|auth[_-]?token|secret[_-]?key|private[_-]?key|password|passwd|pwd|secret|token|auth)[\"']?\s*[:=]\s*[\"']?"
    r")"
    r"(?!\[REDACTED\b)([^\s'\",;&\]]+)",
    re.IGNORECASE,
)
_TOKEN_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"github_pat_[A-Za-z0-9_]{12,}"
    r"|gh[pousr]_[A-Za-z0-9_]{12,}"
    r"|sk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{12,}"
    r"|AIza[0-9A-Za-z_-]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|SG\.[A-Za-z0-9_-]{12,}(?:\.[A-Za-z0-9_-]{12,})?"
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
    r"(/home/)(?!(?:<USER>|linuxbrew|\[REDACTED-USER\])(?:/|$|;))([^/\r\n\s\"';]+)"
)
_WIN_USER_PATH_RE = re.compile(
    r"([A-Za-z]:[\\/]+Users[\\/]+)(?!Public(?:[\\/]|$|;)|Default(?:\s+User)?(?:[\\/]|$|;)|All Users(?:[\\/]|$|;)|<USER>(?:[\\/]|$|;)|\[REDACTED-USER\](?:[\\/]|$|;))([^\\/:*?\"<>|\r\n;]+)",
    re.IGNORECASE,
)


def is_local_ip(value: str) -> bool:
    """Return True if value parses as an explicitly allowed local/loopback/unspecified IP."""
    clean = value.strip()
    if "%" in clean:
        clean = clean.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(clean)
    except ValueError:
        return False
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped
    if addr.is_unspecified:
        return True
    return any(addr in net for net in _LOCAL_NETS)


def redact_target_ip(target: str) -> str:
    """Mask raw public IP literals while keeping hostnames and local IPs intact."""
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
        if addr.is_unspecified or any(addr in net for net in _LOCAL_NETS[:5]):
            return candidate
        return "[REDACTED-IP]"

    return _IPV4_RE.sub(_sub_ip, text)


def _mask_ipv6_literals(text: str) -> str:
    def _sub_v6(match: re.Match[str]) -> str:
        candidate = match.group(1)
        if candidate.count(":") < 2:
            return candidate
        try:
            addr = ipaddress.IPv6Address(candidate)
        except ValueError:
            return candidate
        if is_local_ip(str(addr)):
            return candidate
        return "[REDACTED-IP]"

    return _IPV6_RE.sub(_sub_v6, text)


def _sanitize_url_match(match: re.Match[str]) -> str:
    raw_url = match.group(1)
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return _URL_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", raw_url)

    scheme = parts.scheme
    host = parts.hostname or ""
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
    if not text:
        return text
    cleaned = _URL_RE.sub(_sanitize_url_match, text)
    cleaned = _URL_USERINFO_RE.sub(r"\1[REDACTED-SECRET]@", cleaned)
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
    "instance-data",
    "metadata",
    "100.100.100.200",
    "169.254.169.254",
    "fd00:ec2::254",
})
_ALWAYS_BLOCKED_IMDS_NETS = (
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("100.100.100.200/32"),
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fd00:ec2::254/128"),
    ipaddress.ip_network("::/128"),
)


def _is_always_blocked_imds_ip(ip_str: str) -> bool:
    clean = ip_str.strip().strip("[]").split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(clean)
    except ValueError:
        return False
    mapped = getattr(addr, "ipv4_mapped", None)
    if mapped is not None:
        addr = mapped
    return any(addr in net for net in _ALWAYS_BLOCKED_IMDS_NETS)


def validate_external_http_url(url: str, allow_internal: bool = False) -> str:
    """Validate HTTP(S) scheme, control chars, and SSRF protection against metadata & internal targets."""
    low = url.lower()
    if any(ch in url for ch in ("\r", "\n", "\x00")) or "%0d" in low or "%0a" in low or "%00" in low:
        raise ValueError("URL must not contain CR/LF/NUL control characters.")

    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme '{scheme or 'empty'}'; only http/https allowed.")

    host = (parsed.hostname or "").strip().rstrip(".").lower()
    if not host:
        raise ValueError("URL must contain a valid hostname.")

    # Cloud IMDS & wildcard/unspecified targets stay blocked even when allow_internal=True
    if host in _ALWAYS_BLOCKED_METADATA_HOSTS or host.endswith(".internal") or _is_always_blocked_imds_ip(host):
        raise ValueError("Blocked cloud metadata/link-local SSRF target under SSRF protection.")

    if not allow_internal:
        if host == "localhost" or host.endswith((".local", ".localhost", ".localdomain", ".onion", ".home.arpa", ".lan", ".arpa")):
            raise ValueError("Blocked internal/local hostname under SSRF protection.")
        if is_local_ip(host):
            raise ValueError("Blocked loopback/private/link-local IP address under SSRF protection.")

    try:
        addr_infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror:
        addr_infos = []
    for info in addr_infos:
        resolved_ip = str(info[4][0])
        if _is_always_blocked_imds_ip(resolved_ip):
            raise ValueError("Blocked hostname resolving to cloud metadata/link-local IP under SSRF protection.")
        if not allow_internal and is_local_ip(resolved_ip):
            raise ValueError("Blocked hostname resolving to internal/private IP under SSRF protection.")

    return parsed.geturl()


def make_safe_redirect_handler(allow_internal: bool = False) -> type[urllib.request.HTTPRedirectHandler]:
    """Return an HTTPRedirectHandler validating each redirect hop with validate_external_http_url."""

    class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
            validate_external_http_url(newurl, allow_internal=allow_internal)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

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
