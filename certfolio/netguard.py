"""SSRF-hardened fetching of user-supplied URLs.

Defences: https only, no userinfo, port 443 only, strict domain allowlist, no IP
literals, DNS resolved once and *every* answer must be a global address, the
connection is pinned to the validated IP (no rebinding between check and use),
redirects are re-validated hop by hop, response size and content-type are capped.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

MAX_URL_LEN = 2048
MAX_REDIRECTS = 3
REDIRECT_CODES = {301, 302, 303, 307, 308}


class UnsafeURL(ValueError):
    pass


class FetchError(RuntimeError):
    pass


@dataclass(frozen=True)
class ValidatedURL:
    url: str
    host: str
    path: str
    ip: str


@dataclass(frozen=True)
class FetchResult:
    url: str
    content_type: str
    body: bytes


def is_public_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


def default_resolver(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return []
    return sorted({i[4][0] for i in infos})


def host_allowed(host: str, allowlist) -> bool:
    return any(host == d or host.endswith("." + d) for d in allowlist)


def validate_url(url: str, allowlist, resolver=default_resolver) -> ValidatedURL:
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LEN:
        raise UnsafeURL("empty or oversized URL")
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
        port = parts.port
    except ValueError as exc:
        raise UnsafeURL(f"malformed URL: {exc}") from exc
    if parts.scheme != "https":
        raise UnsafeURL("only https is allowed")
    if parts.username or parts.password:
        raise UnsafeURL("credentials in URL are not allowed")
    if not host:
        raise UnsafeURL("missing host")
    if port not in (None, 443):
        raise UnsafeURL("only port 443 is allowed")
    try:
        ipaddress.ip_address(host)
        raise UnsafeURL("IP literals are not allowed")
    except ValueError:
        pass
    if not host_allowed(host, allowlist):
        raise UnsafeURL(f"host not in allowlist: {host}")
    ips = resolver(host)
    if not ips:
        raise UnsafeURL("host did not resolve")
    if not all(is_public_ip(ip) for ip in ips):
        raise UnsafeURL("host resolves to a non-public address")
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return ValidatedURL(url=url, host=host, path=path, ip=ips[0])


class _PinnedHTTPS(http.client.HTTPSConnection):
    """TLS connection to a pre-validated IP while keeping SNI/cert checks on the hostname."""

    def __init__(self, host: str, ip: str, timeout: float):
        super().__init__(host, 443, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def http_transport(v: ValidatedURL, max_bytes: int, timeout: float = 10.0):
    conn = _PinnedHTTPS(v.host, v.ip, timeout)
    try:
        conn.request(
            "GET",
            v.path,
            headers={
                "User-Agent": "certfolio/1.0 (+personal certificate portfolio)",
                "Accept": "text/html,application/pdf;q=0.9",
                "Accept-Encoding": "identity",
            },
        )
        resp = conn.getresponse()
        body = resp.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise FetchError("response too large")
        return resp.status, {k.lower(): val for k, val in resp.getheaders()}, body
    except (OSError, http.client.HTTPException) as exc:
        raise FetchError(f"network error: {exc}") from exc
    finally:
        conn.close()


def safe_fetch(
    url: str,
    allowlist,
    *,
    max_bytes: int,
    allowed_types=("text/html", "application/pdf"),
    resolver=default_resolver,
    transport=http_transport,
) -> FetchResult:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        v = validate_url(current, allowlist, resolver=resolver)
        status, headers, body = transport(v, max_bytes)
        if status in REDIRECT_CODES:
            loc = headers.get("location")
            if not loc:
                raise FetchError("redirect without Location")
            current = urljoin(current, loc)
            continue
        if status != 200:
            raise FetchError(f"unexpected HTTP status {status}")
        ctype = headers.get("content-type", "").split(";")[0].strip().lower()
        if ctype not in allowed_types:
            raise FetchError(f"content-type not allowed: {ctype or 'missing'}")
        if len(body) > max_bytes:
            raise FetchError("response too large")
        return FetchResult(url=current, content_type=ctype, body=body)
    raise FetchError("too many redirects")
