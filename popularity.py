import ipaddress
import re
import time
from urllib.parse import urlparse

import requests

from main import HEADERS, TIMEOUT, normalize_url

API = "https://tranco-list.eu/api/ranks/domain/{}"
DOMAIN_RE = re.compile(r"^[a-z0-9.-]+$")


def candidate_domains(host):
    """www.blog.example.com -> blog.example.com, example.com (at most 3 tries)."""
    host = host.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    labels = host.split(".")
    out = []
    while len(labels) >= 2 and len(out) < 3:
        out.append(".".join(labels))
        labels = labels[1:]
    return out


def fetch_ranks(domain):
    response = requests.get(API.format(domain), headers=HEADERS, timeout=TIMEOUT)
    if response.status_code == 429:
        raise RuntimeError("Rate limit reached (1 query per second). Try again in a moment.")
    if response.status_code == 403:
        raise RuntimeError("The Tranco service is temporarily unavailable.")
    response.raise_for_status()
    return response.json().get("ranks", [])


def tier(rank):
    for limit, label in ((1_000, "Top 1K"), (10_000, "Top 10K"),
                         (100_000, "Top 100K"), (1_000_000, "Top 1M")):
        if rank <= limit:
            return label
    return "Outside top 1M"


def sparkline(values, width=600, height=120, pad=8):
    """Simple SVG line chart. Better (smaller) rank is drawn higher."""
    if len(values) < 2:
        return ""
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    step = (width - 2 * pad) / (len(values) - 1)
    points = []
    for i, v in enumerate(values):
        x = pad + i * step
        y = pad + (v - lo) / span * (height - 2 * pad)
        points.append(f"{x:.1f},{y:.1f}")
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="Rank over time"><polyline fill="none" stroke="#2563eb" '
        f'stroke-width="2" points="{" ".join(points)}"/></svg>'
    )


def popularity(url):
    result = {"error": "", "headline": "", "cards": [], "checks": [], "table": None,
              "chart": "", "note": ""}
    host = urlparse(normalize_url(url)).hostname
    if not host:
        result["error"] = "Invalid address."
        return result
    try:
        ipaddress.ip_address(host)
        result["error"] = "Popularity ranks only exist for domain names, not IP addresses."
        return result
    except ValueError:
        pass

    ranks, domain = [], ""
    try:
        for i, candidate in enumerate(candidate_domains(host)):
            if not DOMAIN_RE.match(candidate):
                continue
            if i > 0:
                time.sleep(1.1)  # the API allows 1 query per second
            ranks = fetch_ranks(candidate)
            if ranks:
                domain = candidate
                break
    except RuntimeError as e:
        result["error"] = str(e)
        return result
    except requests.exceptions.Timeout:
        result["error"] = "The Tranco service did not answer in time."
        return result
    except (requests.exceptions.RequestException, ValueError) as e:
        result["error"] = f"Could not get popularity data: {e}"
        return result

    result["note"] = ("Data: Tranco list (tranco-list.eu). The rank shows relative popularity, "
                      "not visitor counts. A lower number means a more popular site.")
    if not ranks:
        result["headline"] = f"{host} is not in the Tranco top 1M list."
        result["note"] += " Small or new sites usually are not ranked."
        return result

    ranks = sorted(ranks, key=lambda r: r["date"])
    values = [r["rank"] for r in ranks]
    current = values[-1]
    old = values[-8] if len(values) >= 8 else values[0]
    diff = old - current  # positive means the rank number got smaller (better)
    if diff > old * 0.05:
        trend = "Rising"
    elif diff < -old * 0.05:
        trend = "Falling"
    else:
        trend = "Stable"

    result["headline"] = f"{domain}: rank #{current:,}"
    result["cards"] = [
        ("Current rank", f"#{current:,}"),
        ("Tier", tier(current)),
        ("Best (period)", f"#{min(values):,}"),
        ("Worst (period)", f"#{max(values):,}"),
        ("Trend (7 days)", trend),
    ]
    result["chart"] = sparkline(values)
    result["table"] = {
        "title": "Recent daily ranks",
        "headers": ["Date", "Rank"],
        "rows": [[r["date"], f"#{r['rank']:,}"] for r in reversed(ranks[-7:])],
    }
    return result
