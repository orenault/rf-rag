"""Explicit, bounded HTTPS downloads for the RF workspace indexer."""
import http.client
from ipaddress import ip_address
from pathlib import PurePosixPath
import socket
import ssl
import time
from urllib.parse import unquote, urljoin, urlsplit

from rf_rag.fs.file_walker import DEFAULT_TYPES


RF_SUFFIXES = {suffix for group in DEFAULT_TYPES.values() for suffix in group}
MAX_DOWNLOAD = 16 * 1024 * 1024
MAX_REDIRECTS = 3
MARKETSQUARE = "https://api.github.com/orgs/MarketSquare/repos"


class DownloadError(Exception):
    """The source could not be fetched over verified HTTPS."""


class RemoteNotFound(DownloadError):
    """The public source returned HTTP 404."""


def validate_url(url: str, *, require_suffix: bool = True, extra_suffixes: frozenset[str] = frozenset()) -> str:
    if len(url) > 2048 or not url.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise ValueError("Use an ASCII URL with percent-encoded paths, at most 2048 characters.")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.port not in (443, None)
            or parsed.username is not None or parsed.query or parsed.fragment
            or "\\" in url or "?" in url or "#" in url):
        raise ValueError("Use a public HTTPS URL on port 443 without credentials, query or fragment.")
    if parsed.hostname.rstrip(".").split(".")[-1] == "localhost":
        raise ValueError("A public host is required.")
    try:
        address = ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        _check_address(address)
    suffix = PurePosixPath(unquote(parsed.path)).suffix.lower()
    if require_suffix and suffix not in RF_SUFFIXES | {".zip"} | extra_suffixes:
        raise ValueError("Expected a .robot, .resource, .py or .zip URL.")
    return url


def _check_address(address) -> None:
    if (not address.is_global or address.is_multicast or address.is_reserved
            or address.is_loopback or address.is_link_local
            or getattr(address, "is_site_local", False)
            or getattr(address, "ipv4_mapped", None) is not None):
        raise ValueError("Only public IP addresses are allowed.")


def _public_address(host: str) -> str:
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses:
        raise DownloadError("No address found for the remote host.")
    for _, _, _, _, target in addresses:
        _check_address(ip_address(target[0]))
    return addresses[0][4][0]


def _connect(host: str) -> http.client.HTTPSConnection:
    # Pin the checked IP, but verify the TLS certificate against the original host.
    address = _public_address(host)
    connection = http.client.HTTPSConnection(host, timeout=15)
    with socket.create_connection((address, 443), timeout=15) as raw:
        connection.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
    return connection



def download(url: str, *, extra_suffixes: frozenset[str] = frozenset(),
             require_suffix: bool = True, market_page: int = 0) -> bytes:
    """Never use proxies, implicit credentials or unvalidated redirect targets."""
    validate_url(url, extra_suffixes=extra_suffixes, require_suffix=require_suffix)
    if market_page and (url != MARKETSQUARE or not 1 <= market_page <= 5):
        raise ValueError("Invalid MarketSquare page.")
    deadline = time.monotonic() + 60
    try:
        for _ in range(MAX_REDIRECTS + 1):
            target = urlsplit(url)
            conn = _connect(target.hostname)
            try:
                path = target.path or "/"
                if market_page:
                    path += f"?per_page=100&page={market_page}"
                conn.request("GET", path, headers={
                    "User-Agent": "RF-RAG", "Accept-Encoding": "identity",
                })
                response = conn.getresponse()
                if response.status in (301, 302, 303, 307, 308):
                    if market_page:
                        raise DownloadError("Unexpected MarketSquare redirect.")
                    location = response.getheader("Location")
                    if not location:
                        raise DownloadError("Redirect without a destination.")
                    # Archive services may redirect a .zip URL to an extensionless download.
                    url = validate_url(urljoin(url, location), require_suffix=False)
                    continue
                if response.status == 404:
                    raise RemoteNotFound("Remote server returned HTTP 404.")
                if response.status != 200:
                    raise DownloadError(f"Remote server returned HTTP {response.status}.")
                if response.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise DownloadError("Unsupported HTTP content encoding.")
                if "text/html" in response.getheader("Content-Type", "").lower():
                    raise DownloadError("Expected a raw RF file or ZIP, not an HTML page.")
                length = response.getheader("Content-Length")
                if length and int(length) > MAX_DOWNLOAD:
                    raise ValueError("Download exceeds 16 MiB.")
                data = bytearray()
                while chunk := response.read(64 * 1024):
                    if time.monotonic() > deadline:
                        raise DownloadError("Download timed out.")
                    data.extend(chunk)
                    if len(data) > MAX_DOWNLOAD:
                        raise ValueError("Download exceeds 16 MiB.")
                if length is not None and len(data) != int(length):
                    raise DownloadError("Incomplete download.")
                return bytes(data)
            finally:
                conn.close()
    except (OSError, http.client.HTTPException) as exc:
        raise DownloadError("Cannot reach the public HTTPS source or verify its certificate.") from exc
    raise DownloadError("Too many redirects.")
