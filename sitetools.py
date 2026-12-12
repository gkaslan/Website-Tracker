import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

from main import HEADERS, TIMEOUT, normalize_url

MAX_HTML_BYTES = 1024 * 1024  # read at most 1 MB of HTML
MAX_HOPS = 10


def _check(name, value, level, tip=""):
    return {"name": name, "value": value, "level": level, "tip": tip}


def _empty():
    return {"error": "", "headline": "", "cards": [], "checks": [], "table": None,
            "chart": "", "note": ""}


def _score(checks):
    points = {"good": 1, "warn": 0.5, "bad": 0}
    return round(100 * sum(points[c["level"]] for c in checks) / len(checks))


def fetch_html(url):
    """One GET request. Returns (response, html_text). Reads at most 1 MB."""
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
    body = bytearray()
    for chunk in response.iter_content(chunk_size=65536):
        body.extend(chunk)
        if len(body) >= MAX_HTML_BYTES:
            break
    response.close()
    html = bytes(body).decode(response.encoding or "utf-8", errors="replace")
    return response, html


# ---------------------------------------------------------------- SEO

class SeoParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self.h1 = 0
        self.imgs = 0
        self.imgs_no_alt = 0
        self.meta = {}
        self.canonical = ""
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img":
            self.imgs += 1
            if "alt" not in a:
                self.imgs_no_alt += 1
        elif tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "link" and "canonical" in a.get("rel", "").lower():
            self.canonical = a.get("href", "")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _exists(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
        r.close()
        return r.status_code == 200
    except requests.exceptions.RequestException:
        return False


def seo_check(url):
    url = normalize_url(url)
    result = _empty()
    try:
        response, html = fetch_html(url)
    except requests.exceptions.RequestException as e:
        result["error"] = f"Could not load the page: {e}"
        return result

    parser = SeoParser()
    parser.feed(html)
    checks = result["checks"]

    title = parser.title.strip()
    if not title:
        checks.append(_check("Title tag", "missing", "bad", "Every page needs a <title>."))
    elif 10 <= len(title) <= 60:
        checks.append(_check("Title tag", f"{len(title)} characters", "good"))
    else:
        checks.append(_check("Title tag", f"{len(title)} characters", "warn",
                             "Aim for roughly 10-60 characters."))

    desc = parser.meta.get("description", "").strip()
    if not desc:
        checks.append(_check("Meta description", "missing", "bad",
                             "Search results use it as the snippet under the title."))
    elif 50 <= len(desc) <= 160:
        checks.append(_check("Meta description", f"{len(desc)} characters", "good"))
    else:
        checks.append(_check("Meta description", f"{len(desc)} characters", "warn",
                             "Aim for roughly 50-160 characters."))

    if parser.h1 == 1:
        checks.append(_check("H1 heading", "exactly 1", "good"))
    elif parser.h1 == 0:
        checks.append(_check("H1 heading", "none", "bad", "Add one main <h1> heading."))
    else:
        checks.append(_check("H1 heading", f"{parser.h1} found", "warn",
                             "Usually one <h1> per page is best."))

    if parser.imgs == 0:
        checks.append(_check("Image alt text", "no images", "good"))
    elif parser.imgs_no_alt == 0:
        checks.append(_check("Image alt text", f"all {parser.imgs} images have alt", "good"))
    else:
        checks.append(_check("Image alt text",
                             f"{parser.imgs_no_alt} of {parser.imgs} missing", "warn",
                             "Alt text helps accessibility and image search."))

    checks.append(_check("Viewport meta (mobile)",
                         "present" if "viewport" in parser.meta else "missing",
                         "good" if "viewport" in parser.meta else "bad",
                         "Without it the page may look bad on phones."))
    checks.append(_check("Language attribute",
                         parser.lang or "missing", "good" if parser.lang else "warn",
                         "Add lang=\"en\" (or your language) to the <html> tag."))
    checks.append(_check("Canonical link",
                         "present" if parser.canonical else "missing",
                         "good" if parser.canonical else "warn",
                         "A canonical link avoids duplicate-content problems."))

    og = [k for k in ("og:title", "og:description", "og:image") if parser.meta.get(k)]
    checks.append(_check("Open Graph tags", f"{len(og)}/3",
                         "good" if len(og) == 3 else "warn",
                         "Controls how links look when shared (Discord, Slack, etc.)."))

    root = f"{urlparse(response.url).scheme}://{urlparse(response.url).netloc}"
    for name, path in (("robots.txt", "/robots.txt"), ("sitemap.xml", "/sitemap.xml"),
                       ("favicon.ico", "/favicon.ico")):
        ok = _exists(root + path)
        checks.append(_check(name, "found" if ok else "not found",
                             "good" if ok else "warn",
                             "" if ok else f"No {name} at the site root."))

    result["headline"] = f"SEO score: {_score(checks)}/100"
    result["cards"] = [("Page title", title or "-"), ("Status code", str(response.status_code))]
    result["note"] = ("Basic on-page checks of one page, not a full SEO audit. "
                      "Pages that build their content with JavaScript may look emptier here "
                      "than in a browser.")
    return result


# ---------------------------------------------------------------- Tech detector

HEADER_SIGNS = [
    ("cf-ray", "CDN / hosting", "Cloudflare"),
    ("x-vercel-id", "CDN / hosting", "Vercel"),
    ("x-nf-request-id", "CDN / hosting", "Netlify"),
    ("x-github-request-id", "CDN / hosting", "GitHub Pages"),
    ("x-amz-cf-id", "CDN / hosting", "Amazon CloudFront"),
    ("x-fastly-request-id", "CDN / hosting", "Fastly"),
    ("x-azure-ref", "CDN / hosting", "Azure Front Door"),
]

COOKIE_SIGNS = [
    ("phpsessid", "Backend", "PHP"),
    ("laravel_session", "Backend", "Laravel"),
    ("jsessionid", "Backend", "Java"),
    ("asp.net_sessionid", "Backend", "ASP.NET"),
    ("connect.sid", "Backend", "Node.js (Express)"),
]

HTML_SIGNS = [
    ("/wp-content/", "CMS / site builder", "WordPress"),
    ("cdn.shopify.com", "CMS / site builder", "Shopify"),
    ("wixstatic.com", "CMS / site builder", "Wix"),
    ("static.squarespace.com", "CMS / site builder", "Squarespace"),
    ("assets.website-files.com", "CMS / site builder", "Webflow"),
    ("/_next/", "JavaScript framework", "Next.js"),
    ("__next_data__", "JavaScript framework", "Next.js"),
    ("/_nuxt/", "JavaScript framework", "Nuxt"),
    ("ng-version", "JavaScript framework", "Angular"),
    ("data-reactroot", "JavaScript framework", "React"),
    ("___gatsby", "JavaScript framework", "Gatsby"),
    ("astro-island", "JavaScript framework", "Astro"),
    ("__sveltekit", "JavaScript framework", "SvelteKit"),
    ("data-v-", "JavaScript framework", "Vue"),
    ("bootstrap.min", "UI library", "Bootstrap"),
    ("tailwindcss", "UI library", "Tailwind CSS"),
    ("jquery", "UI library", "jQuery"),
    ("fontawesome", "UI library", "Font Awesome"),
    ("fonts.googleapis.com", "Fonts", "Google Fonts"),
    ("use.typekit.net", "Fonts", "Adobe Fonts"),
    ("googletagmanager.com/gtag/js", "Analytics", "Google Analytics"),
    ("google-analytics.com", "Analytics", "Google Analytics"),
    ("googletagmanager.com/gtm.js", "Analytics", "Google Tag Manager"),
    ("plausible.io", "Analytics", "Plausible"),
    ("static.hotjar.com", "Analytics", "Hotjar"),
    ("connect.facebook.net", "Analytics", "Meta Pixel"),
    ("static.cloudflareinsights.com", "Analytics", "Cloudflare Web Analytics"),
]


def detect_tech(url):
    url = normalize_url(url)
    result = _empty()
    try:
        response, html = fetch_html(url)
    except requests.exceptions.RequestException as e:
        result["error"] = f"Could not load the page: {e}"
        return result

    found = {}  # (category, name) -> evidence

    def add(category, name, evidence):
        found.setdefault((category, name), evidence)

    headers = response.headers
    if headers.get("Server"):
        add("Web server", headers["Server"], "Server header")
    if headers.get("X-Powered-By"):
        add("Backend", headers["X-Powered-By"], "X-Powered-By header")
    for header, category, name in HEADER_SIGNS:
        if header in headers:
            add(category, name, f"{header} header")
    cookies = headers.get("Set-Cookie", "").lower()
    for needle, category, name in COOKIE_SIGNS:
        if needle in cookies:
            add(category, name, "cookie name")

    low = html.lower()
    for needle, category, name in HTML_SIGNS:
        if needle in low:
            add(category, name, f"page contains \"{needle}\"")
    parser = SeoParser()
    parser.feed(html)
    generator = parser.meta.get("generator", "").strip()
    if generator:
        add("Generator tag", generator, "meta generator")

    order = ["Web server", "CDN / hosting", "Backend", "CMS / site builder",
             "JavaScript framework", "UI library", "Fonts", "Analytics", "Generator tag"]
    rows = []
    for category in order:
        for (cat, name), evidence in found.items():
            if cat == category:
                rows.append([category, name, evidence])

    result["headline"] = f"{len(rows)} technologies detected" if rows else "Nothing detected"
    result["table"] = {"title": "Detected technologies",
                       "headers": ["Category", "Technology", "Evidence"], "rows": rows}
    result["cards"] = [("Status code", str(response.status_code)),
                       ("Final URL", response.url)]
    result["note"] = ("These are guesses based on headers and page source. They can be wrong "
                      "or incomplete, and sites can hide or fake them.")
    return result


# ---------------------------------------------------------------- Redirect tracer

def trace_redirects(url):
    url = normalize_url(url)
    result = _empty()
    rows, seen, current = [], set(), url
    loop = too_many = False
    total_start = time.perf_counter()
    final_status = None

    for step in range(1, MAX_HOPS + 1):
        if current in seen:
            loop = True
            break
        seen.add(current)
        start = time.perf_counter()
        try:
            r = requests.get(current, headers=HEADERS, timeout=TIMEOUT,
                             allow_redirects=False, stream=True)
            r.close()
        except requests.exceptions.RequestException as e:
            result["error"] = f"Step {step} failed ({current}): {e}"
            break
        ms = round((time.perf_counter() - start) * 1000)
        rows.append([str(step), current, str(r.status_code), f"{ms} ms"])
        final_status = r.status_code
        location = r.headers.get("Location")
        if r.status_code in (301, 302, 303, 307, 308) and location:
            current = urljoin(current, location)
        else:
            break
    else:
        too_many = True

    if result["error"] and not rows:
        return result

    hops = max(len(rows) - 1, 0)
    total = round((time.perf_counter() - total_start) * 1000)
    result["table"] = {"title": "Redirect chain",
                       "headers": ["Step", "URL", "Status", "Time"], "rows": rows}
    result["cards"] = [("Redirects", str(hops)), ("Final status", str(final_status or "-")),
                       ("Total time", f"{total} ms")]
    if loop:
        result["headline"] = "Redirect loop detected"
    elif too_many:
        result["headline"] = f"Stopped after {MAX_HOPS} steps"
    else:
        result["headline"] = f"{hops} redirect(s) before the final page"

    level = "good" if hops <= 1 else "warn" if hops == 2 else "bad"
    result["checks"].append(_check("Number of redirects", str(hops), level,
                                   "Every redirect adds an extra request before the page loads."))
    final_https = current.startswith("https://")
    result["checks"].append(_check("Final page uses HTTPS", "yes" if final_https else "no",
                                   "good" if final_https else "warn",
                                   "" if final_https else "The final address is not encrypted."))
    if loop or too_many:
        result["checks"].append(_check("Chain ends properly", "no", "bad",
                                       "The redirects never reach a final page."))
    return result
