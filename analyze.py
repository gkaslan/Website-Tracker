import socket
import ssl
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from main import HEADERS, TIMEOUT, normalize_url

MAX_BYTES = 5 * 1024 * 1024  # read at most 5 MB


def _ms(start):
    return round((time.perf_counter() - start) * 1000)


def _level(value, good, warn):
    if value <= good:
        return "good"
    if value <= warn:
        return "warn"
    return "bad"


def _check(name, value, level, tip=""):
    return {"name": name, "value": value, "level": level, "tip": tip}


def format_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def measure_connection(host, port, use_tls):
    """Measures DNS, TCP and TLS times separately and reads the certificate."""
    info = {
        "dns_ms": None,
        "connect_ms": None,
        "tls_ms": None,
        "cert_days": None,
        "cert_expires": "",
        "cert_error": "",
    }

    start = time.perf_counter()
    ip = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0][4][0]
    info["dns_ms"] = _ms(start)

    start = time.perf_counter()
    sock = socket.create_connection((ip, port), timeout=TIMEOUT)
    info["connect_ms"] = _ms(start)

    try:
        if use_tls:
            context = ssl.create_default_context()
            start = time.perf_counter()
            try:
                with context.wrap_socket(sock, server_hostname=host) as tls:
                    info["tls_ms"] = _ms(start)
                    cert = tls.getpeercert()
                    expires = ssl.cert_time_to_seconds(cert["notAfter"])
                    info["cert_days"] = int((expires - time.time()) // 86400)
                    info["cert_expires"] = datetime.fromtimestamp(
                        expires, tz=timezone.utc
                    ).strftime("%Y-%m-%d")
            except ssl.SSLError as e:
                info["cert_error"] = getattr(e, "verify_message", "") or str(e)
    finally:
        sock.close()
    return info


def analyze_url(url):
    url = normalize_url(url)
    parsed = urlparse(url)
    host = parsed.hostname
    result = {"url": url, "error": "", "timings": [], "info": [], "checks": [], "score": None}

    if not host:
        result["error"] = "Invalid address."
        return result

    use_tls = parsed.scheme == "https"
    port = parsed.port or (443 if use_tls else 80)

    # 1) Connection stages
    try:
        conn = measure_connection(host, port, use_tls)
    except socket.gaierror:
        result["error"] = "Address not found (DNS error)."
        return result
    except TimeoutError:
        result["error"] = f"Could not connect within {TIMEOUT} seconds."
        return result
    except OSError as e:
        result["error"] = f"Could not connect: {e}"
        return result

    # 2) Download the page
    try:
        start = time.perf_counter()
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
        ttfb = _ms(start)
        body = bytearray()
        truncated = False
        for chunk in response.iter_content(chunk_size=65536):
            body.extend(chunk)
            if len(body) >= MAX_BYTES:
                truncated = True
                break
        total = _ms(start)
        response.close()
    except requests.exceptions.Timeout:
        result["error"] = f"Site did not respond within {TIMEOUT} seconds."
        return result
    except requests.exceptions.SSLError:
        result["error"] = "SSL error: the certificate could not be verified."
        return result
    except requests.exceptions.RequestException as e:
        result["error"] = f"Request failed: {e}"
        return result

    headers = response.headers
    size = len(body)
    encoding = headers.get("Content-Encoding", "")
    redirects = len(response.history)

    result["timings"] = [
        {"label": "DNS", "ms": conn["dns_ms"]},
        {"label": "TCP connect", "ms": conn["connect_ms"]},
        {"label": "TLS handshake", "ms": conn["tls_ms"]},
        {"label": "Time to first byte (TTFB)", "ms": ttfb},
        {"label": "Total load time", "ms": total},
    ]
    result["info"] = [
        ("Status code", str(response.status_code)),
        ("Final URL", response.url),
        ("Page size", format_size(size) + (" (cut off at 5 MB)" if truncated else "")),
        ("Content type", headers.get("Content-Type", "-")),
        ("Server", headers.get("Server", "-")),
    ]

    # 3) Checks
    checks = result["checks"]

    checks.append(_check(
        "Time to first byte", f"{ttfb} ms", _level(ttfb, 300, 800),
        "If the server is slow to answer, consider caching or faster hosting."))
    checks.append(_check(
        "Total load time", f"{total} ms", _level(total, 1000, 3000),
        "Smaller pages and fewer redirects make it faster."))
    checks.append(_check(
        "Page size", format_size(size), _level(size, 1024 * 1024, 3 * 1024 * 1024),
        "Compress images and remove unused code."))

    if encoding in ("gzip", "br", "zstd", "deflate"):
        checks.append(_check("Compression", encoding, "good"))
    else:
        checks.append(_check(
            "Compression", "none", "warn" if size > 10 * 1024 else "good",
            "Turning on gzip or brotli on the server reduces the transfer size."))

    checks.append(_check(
        "Redirects", str(redirects), _level(redirects, 1, 2),
        "Every redirect is an extra request."))

    checks.append(_check(
        "Caching (Cache-Control)", "present" if "Cache-Control" in headers else "missing",
        "good" if "Cache-Control" in headers else "warn",
        "A caching header makes repeat visits faster."))

    if use_tls:
        checks.append(_check("HTTPS", "yes", "good"))
        if conn["cert_error"]:
            checks.append(_check("SSL certificate", conn["cert_error"], "bad",
                                 "The certificate cannot be verified."))
        elif conn["cert_days"] is not None:
            days = conn["cert_days"]
            level = "good" if days > 30 else "warn" if days >= 7 else "bad"
            checks.append(_check(
                "SSL expiry", f"{days} days left ({conn['cert_expires']})", level,
                "The certificate should be renewed before it expires."))
    else:
        checks.append(_check("HTTPS", "no", "bad", "The connection is not encrypted, use https."))

    wanted = ("Strict-Transport-Security", "Content-Security-Policy", "X-Content-Type-Options")
    present = [h for h in wanted if h in headers]
    level = "good" if len(present) == 3 else "warn" if present else "bad"
    checks.append(_check(
        "Security headers", f"{len(present)}/{len(wanted)}", level,
        "Missing: " + (", ".join(h for h in wanted if h not in headers) or "none")))

    points = {"good": 1, "warn": 0.5, "bad": 0}
    result["score"] = round(100 * sum(points[c["level"]] for c in checks) / len(checks))
    return result
