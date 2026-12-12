import csv
from collections import defaultdict

from flask import Flask, render_template_string, request

from analyze import analyze_url
from popularity import popularity
from sitetools import detect_tech, seo_check, trace_redirects
from main import RESULTS_FILE, STATUS_EXPLANATIONS, STATUS_ORDER, check_url, save_results

app = Flask(__name__)

MAX_URLS = 10

STYLE = """
    body { font-family: system-ui, sans-serif; background: #f4f5f7; color: #1c1e21;
           margin: 0; padding: 2rem 1rem; }
    .box { max-width: 760px; margin: 0 auto; background: #fff; padding: 1.5rem;
           border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,.1); }
    h1 { margin-top: 0; font-size: 1.5rem; }
    h2 { font-size: 1.1rem; margin-top: 1.5rem; word-break: break-all; }
    textarea, input[type=text] { width: 100%; box-sizing: border-box; padding: .6rem;
               font-size: 1rem; border: 1px solid #ccd0d5; border-radius: 8px; }
    textarea { min-height: 110px; }
    button { margin-top: .75rem; padding: .6rem 1.2rem; font-size: 1rem; border: 0;
             border-radius: 8px; background: #2563eb; color: #fff; cursor: pointer; }
    button:hover { background: #1d4ed8; }
    a { color: #2563eb; }
    .nav { margin: 0 0 1rem; }
    .hint { color: #606770; font-size: .9rem; }
    .error { color: #b91c1c; }
    table { width: 100%; border-collapse: collapse; margin-top: .75rem; }
    th, td { text-align: left; padding: .5rem; border-bottom: 1px solid #e4e6eb;
             vertical-align: top; font-size: .95rem; word-break: break-word; }
    .badge { padding: .15rem .5rem; border-radius: 6px; font-weight: 600; font-size: .85rem; }
    .UP, .good { background: #dcfce7; color: #166534; }
    .REDIRECT { background: #dbeafe; color: #1e40af; }
    .BLOCKED, .warn { background: #fef3c7; color: #92400e; }
    .DOWN, .bad { background: #fee2e2; color: #991b1b; }
    .legend { margin-top: 1.25rem; font-size: .9rem; color: #606770; }
    .legend div { margin: .2rem 0; }
    .score { font-size: 2rem; font-weight: 700; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
            gap: .6rem; margin-top: .75rem; }
    .card { background: #f4f5f7; border-radius: 8px; padding: .6rem .8rem; }
    .card .label { font-size: .8rem; color: #606770; }
    .card .val { font-size: 1.15rem; font-weight: 600; }
"""

NAV = """<p class="nav"><a href="/">Check</a> &middot;
<a href="/analyze">Performance</a> &middot; <a href="/seo">SEO</a> &middot;
<a href="/tech">Tech</a> &middot; <a href="/redirects">Redirects</a> &middot;
<a href="/popularity">Popularity</a> &middot; <a href="/history">History</a></p>"""

PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Website Tracker</title>
  <style>{{ style|safe }}</style>
</head>
<body>
  <div class="box">
    <h1>Website Tracker</h1>
    {{ nav|safe }}
    <form method="post">
      <textarea name="urls" placeholder="One link per line&#10;example.com&#10;github.com">{{ raw }}</textarea>
      <p class="hint">Up to {{ max_urls }} links. You don't have to type https://.</p>
      <button type="submit">Check</button>
    </form>

    {% if error %}<p class="error">{{ error }}</p>{% endif %}

    {% if results %}
    <table>
      <tr><th>Link</th><th>Status</th><th>Time</th><th>Explanation</th></tr>
      {% for r in results %}
      <tr>
        <td>{{ r.url }}</td>
        <td><span class="badge {{ r.status }}">{{ r.status }}</span></td>
        <td>{% if r.ms != "" %}{{ r.ms }} ms{% else %}-{% endif %}</td>
        <td>{{ r.explanation }}</td>
      </tr>
      {% endfor %}
    </table>
    {% endif %}

    <div class="legend">
      {% for s in order %}
      <div><span class="badge {{ s }}">{{ s }}</span> {{ explanations[s] }}</div>
      {% endfor %}
    </div>
  </div>
</body>
</html>
"""

ANALYZE_PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Performance analysis - Website Tracker</title>
  <style>{{ style|safe }}</style>
</head>
<body>
  <div class="box">
    <h1>Performance analysis</h1>
    {{ nav|safe }}
    <form method="post">
      <input type="text" name="url" value="{{ url }}" placeholder="example.com">
      <p class="hint">One request is sent for the page. This is not a load test.</p>
      <button type="submit">Analyze</button>
    </form>

    {% if error %}<p class="error">{{ error }}</p>{% endif %}

    {% if a %}
      <h2>{{ a.url }}</h2>
      {% if a.error %}
        <p class="error">{{ a.error }}</p>
      {% else %}
        <p>Overall score: <span class="score">{{ a.score }}/100</span></p>

        <div class="grid">
          {% for t in a.timings %}
          <div class="card">
            <div class="label">{{ t.label }}</div>
            <div class="val">{% if t.ms is not none %}{{ t.ms }} ms{% else %}-{% endif %}</div>
          </div>
          {% endfor %}
        </div>
        <p class="hint">DNS, TCP and TLS are measured on a separate connection. TTFB and total time come from the page request itself.</p>

        <h2>Checks</h2>
        <table>
          <tr><th>Check</th><th>Result</th><th>Note</th></tr>
          {% for c in a.checks %}
          <tr>
            <td>{{ c.name }}</td>
            <td><span class="badge {{ c.level }}">{{ c.value }}</span></td>
            <td>{% if c.level != "good" %}{{ c.tip }}{% endif %}</td>
          </tr>
          {% endfor %}
        </table>

        <h2>Details</h2>
        <table>
          {% for label, value in a.info %}
          <tr><td>{{ label }}</td><td>{{ value }}</td></tr>
          {% endfor %}
        </table>
      {% endif %}
    {% endif %}
  </div>
</body>
</html>
"""

TOOL_PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{ title }} - Website Tracker</title>
  <style>{{ style|safe }}</style>
</head>
<body>
  <div class="box">
    <h1>{{ title }}</h1>
    {{ nav|safe }}
    <form method="post">
      <input type="text" name="url" value="{{ url }}" placeholder="example.com">
      <p class="hint">{{ hint }}</p>
      <button type="submit">Run</button>
    </form>

    {% if error %}<p class="error">{{ error }}</p>{% endif %}

    {% if r %}
      {% if r.error %}
        <p class="error">{{ r.error }}</p>
      {% else %}
        {% if r.headline %}<h2>{{ r.headline }}</h2>{% endif %}

        {% if r.cards %}
        <div class="grid">
          {% for label, value in r.cards %}
          <div class="card"><div class="label">{{ label }}</div><div class="val">{{ value }}</div></div>
          {% endfor %}
        </div>
        {% endif %}

        {% if r.chart %}<div style="margin-top:1rem">{{ r.chart|safe }}</div>
        <p class="hint">Higher on the chart means a better (more popular) rank.</p>{% endif %}

        {% if r.checks %}
        <table>
          <tr><th>Check</th><th>Result</th><th>Note</th></tr>
          {% for c in r.checks %}
          <tr>
            <td>{{ c.name }}</td>
            <td><span class="badge {{ c.level }}">{{ c.value }}</span></td>
            <td>{% if c.level != "good" %}{{ c.tip }}{% endif %}</td>
          </tr>
          {% endfor %}
        </table>
        {% endif %}

        {% if r.table %}
        <h2>{{ r.table.title }}</h2>
        <table>
          <tr>{% for h in r.table.headers %}<th>{{ h }}</th>{% endfor %}</tr>
          {% for row in r.table.rows %}
          <tr>{% for cell in row %}<td>{{ cell }}</td>{% endfor %}</tr>
          {% endfor %}
        </table>
        {% if not r.table.rows %}<p class="hint">Nothing found.</p>{% endif %}
        {% endif %}

        {% if r.note %}<p class="hint">{{ r.note }}</p>{% endif %}
      {% endif %}
    {% endif %}
  </div>
</body>
</html>
"""

HISTORY_PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>History - Website Tracker</title>
  <style>{{ style|safe }}</style>
</head>
<body>
  <div class="box">
    <h1>History</h1>
    {{ nav|safe }}

    {% if not summary %}
    <p class="hint">No records yet. Check a few links first.</p>
    {% else %}
    <h2>Summary</h2>
    <table>
      <tr><th>Link</th><th>Checks</th><th>Uptime</th><th>Avg. time</th></tr>
      {% for s in summary %}
      <tr>
        <td>{{ s.url }}</td>
        <td>{{ s.checks }}</td>
        <td>%{{ s.uptime }}</td>
        <td>{% if s.avg_ms is not none %}{{ s.avg_ms }} ms{% else %}-{% endif %}</td>
      </tr>
      {% endfor %}
    </table>

    <h2>Last 20 records</h2>
    <table>
      <tr><th>Time</th><th>Link</th><th>Status</th><th>Time</th></tr>
      {% for r in recent %}
      <tr>
        <td>{{ r.timestamp }}</td>
        <td>{{ r.url }}</td>
        <td><span class="badge {{ r.status }}">{{ r.status }}</span></td>
        <td>{% if r.ms %}{{ r.ms }} ms{% else %}-{% endif %}</td>
      </tr>
      {% endfor %}
    </table>
    {% endif %}
  </div>
</body>
</html>
"""


def load_history():
    if not RESULTS_FILE.exists():
        return []
    with RESULTS_FILE.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summarize(rows):
    stats = defaultdict(lambda: {"total": 0, "up": 0, "ms": []})
    for r in rows:
        s = stats[r["url"]]
        s["total"] += 1
        if r["status"] == "UP":
            s["up"] += 1
        if r["ms"]:
            s["ms"].append(int(r["ms"]))

    summary = []
    for url, s in stats.items():
        avg = round(sum(s["ms"]) / len(s["ms"])) if s["ms"] else None
        summary.append({
            "url": url,
            "checks": s["total"],
            "uptime": round(100 * s["up"] / s["total"]),
            "avg_ms": avg,
        })
    return summary


@app.route("/", methods=["GET", "POST"])
def index():
    results = []
    error = ""
    raw = ""
    if request.method == "POST":
        raw = request.form.get("urls", "")
        urls = [line.strip() for line in raw.splitlines() if line.strip()]
        if not urls:
            error = "Please enter at least one link."
        elif len(urls) > MAX_URLS:
            error = f"You can check at most {MAX_URLS} links."
        else:
            results = [check_url(u) for u in urls]
            save_results(results)
    return render_template_string(
        PAGE,
        style=STYLE,
        nav=NAV,
        results=results,
        error=error,
        raw=raw,
        max_urls=MAX_URLS,
        order=STATUS_ORDER,
        explanations=STATUS_EXPLANATIONS,
    )


@app.route("/analyze", methods=["GET", "POST"])
def analyze():
    url = ""
    error = ""
    analysis = None
    if request.method == "POST":
        url = request.form.get("url", "").strip()
        if not url:
            error = "Please enter a link."
        else:
            analysis = analyze_url(url)
    return render_template_string(
        ANALYZE_PAGE,
        style=STYLE,
        nav=NAV,
        url=url,
        error=error,
        a=analysis,
    )


@app.route("/history")
def history():
    rows = load_history()
    return render_template_string(
        HISTORY_PAGE,
        style=STYLE,
        nav=NAV,
        summary=summarize(rows),
        recent=rows[-20:][::-1],
    )


def add_tool(path, title, hint, func):
    """Registers a simple one-link tool page."""
    def view():
        url = ""
        error = ""
        result = None
        if request.method == "POST":
            url = request.form.get("url", "").strip()
            if not url:
                error = "Please enter a link."
            else:
                result = func(url)
        return render_template_string(
            TOOL_PAGE, style=STYLE, nav=NAV, title=title, hint=hint,
            url=url, error=error, r=result,
        )

    view.__name__ = "tool_" + path
    app.add_url_rule("/" + path, view_func=view, methods=["GET", "POST"])


add_tool("seo", "SEO check",
         "Basic on-page SEO checks for one page (a few small extra requests).", seo_check)
add_tool("tech", "Tech detector",
         "Guesses what a site is built with, from its headers and page source.", detect_tech)
add_tool("redirects", "Redirect tracer",
         "Follows redirects step by step and shows the time of each step.", trace_redirects)
add_tool("popularity", "Popularity",
         "Looks up the site's rank in the Tranco top 1M list (takes a few seconds).", popularity)


if __name__ == "__main__":
    app.run(debug=True)
