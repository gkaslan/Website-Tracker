import csv
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

TIMEOUT = 10
HEADERS = {"User-Agent": "SiteHealthChecker/1.0"}
RESULTS_FILE = Path("results.csv")
FIELDS = ["timestamp", "url", "status", "code", "ms", "detail", "explanation"]

STATUS_ORDER = ("UP", "REDIRECT", "BLOCKED", "DOWN")

STATUS_EXPLANATIONS = {
    "UP": "Site is working",
    "REDIRECT": "Site redirects to another address",
    "BLOCKED": "Site blocked the request (could be bot protection or too many requests)",
    "DOWN": "Site is down or returning an error",
}

CODE_EXPLANATIONS = {
    200: "OK",
    301: "Moved permanently",
    302: "Temporary redirect",
    403: "Forbidden",
    404: "Not found",
    429: "Too many requests",
    500: "Server error",
    503: "Service unavailable",
}

DETAIL_EXPLANATIONS = {
    "timeout": f"Site did not respond within {TIMEOUT} seconds",
    "connection/DNS error": "Address not found or connection failed",
}


def normalize_url(url):
    """Adds https:// if the link has no http:// or https:// at the start."""
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def classify(status_code):
    if 200 <= status_code < 300:
        return "UP"
    if 300 <= status_code < 400:
        return "REDIRECT"
    if status_code in (403, 429):
        return "BLOCKED"
    return "DOWN"


def explain(status, code, detail):
    if code == "":
        return DETAIL_EXPLANATIONS.get(detail, "An unexpected error occurred")
    text = STATUS_EXPLANATIONS[status]
    code_text = CODE_EXPLANATIONS.get(code)
    if code_text:
        return f"{text} ({code}: {code_text})"
    return f"{text} ({code})"


def check_url(url):
    url = normalize_url(url)
    result = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "url": url,
        "status": "DOWN",
        "code": "",
        "ms": "",
        "detail": "",
        "explanation": "",
    }
    start = time.perf_counter()
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT,
                                allow_redirects=False)
        result["ms"] = round((time.perf_counter() - start) * 1000)
        result["code"] = response.status_code
        result["status"] = classify(response.status_code)
    except requests.exceptions.Timeout:
        result["detail"] = "timeout"
    except requests.exceptions.ConnectionError:
        result["detail"] = "connection/DNS error"
    except requests.exceptions.RequestException as e:
        result["detail"] = str(e)
    result["explanation"] = explain(result["status"], result["code"], result["detail"])
    return result


def format_result(r):
    if r["code"] != "":
        line = f"{r['url']}  ->  {r['status']}  ({r['code']}, {r['ms']} ms)"
    else:
        line = f"{r['url']}  ->  {r['status']}  ({r['detail']})"
    return f"{line}\n    Explanation: {r['explanation']}"


def print_legend(results, show_all=False):
    seen = {r["status"] for r in results}
    print("\nStatus meanings:")
    for status in STATUS_ORDER:
        if show_all or status in seen:
            print(f"  {status}: {STATUS_EXPLANATIONS[status]}")


def save_results(results):
    is_new = not RESULTS_FILE.exists()
    with RESULTS_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    show_all = "--legend" in sys.argv
    urls = [arg for arg in sys.argv[1:] if arg != "--legend"]

    if not urls:
        print("Usage: python main.py example.com [more links...] [--legend]")
        sys.exit(1)

    results = [check_url(url) for url in urls]
    for r in results:
        print(format_result(r))
    save_results(results)
    print_legend(results, show_all)
