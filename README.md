# Website Tracker

A small Flask app I made to look at websites from a few different angles: is it up, how fast is it, how well is it set up, what is it built with, and how popular is it. You type in a link and it gives you a report.

I'm still working on it, so some stuff is missing (see the bottom).

## How to run it

You need Python 3 installed.

```
git clone https://github.com/gkaslan/website-tracker.git
cd website-tracker
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser. On Windows you can also just double-click `start.bat`, it sets everything up and opens the page for you.

You can also use the basic check from the terminal:

```
python main.py example.com github.com
```

## What's in it

The site has seven pages.

**Check** (the main page): paste one link per line. For each one it shows UP, REDIRECT, BLOCKED or DOWN, the status code, how long it took, and a short explanation. I separated BLOCKED from DOWN because some sites return 403 when they don't like bots, and that doesn't mean the site is actually broken.

**Performance**: measures DNS, TCP connect, TLS handshake, time to first byte and total load time. It also looks at page size, compression, redirects, caching, HTTPS, security headers and how many days are left on the SSL certificate, then gives a score out of 100. The score is my own rough system (good = 1 point, warning = half, bad = 0), so don't take it too seriously.

**SEO**: basic on-page checks like title, meta description, H1, image alt text, viewport, canonical link, Open Graph tags, and whether `robots.txt`, `sitemap.xml` and `favicon.ico` exist.

**Tech**: guesses what a site is built with (web server, CDN, CMS, JavaScript framework, analytics, fonts) by looking at the response headers and the page source.

**Redirects**: follows redirects one step at a time and shows the URL, status and time of every step. It also catches redirect loops.

**Popularity**: looks up the domain in the [Tranco](https://tranco-list.eu) top 1M list and shows the current rank, the tier, the trend over the last week and a small chart. This is a relative popularity rank, not a visitor count. Nobody publishes free exact visitor numbers for other people's sites, so I didn't want to make those up. Small sites usually won't be in the list at all.

**History**: every check from the main page is saved in `results.csv`. This page shows uptime percentage and average response time for each site, plus the last 20 checks.

## Files

- `main.py` does the basic status check and works on its own in the terminal
- `analyze.py` does the performance analysis
- `sitetools.py` has the SEO check, tech detector and redirect tracer
- `popularity.py` talks to the Tranco API
- `app.py` is the Flask app
- `start.bat` is the Windows launcher

## Things to know

- Sites behind Cloudflare or similar can block the request. The tool just reports that as BLOCKED, it doesn't try to get around it.
- The numbers come from one request from my own computer, so they change depending on your connection and the time of day. They are a snapshot, not a real benchmark.
- The tech detector only guesses. Sites can hide or fake the things it looks for.
- The SEO check reads the HTML the server sends, so pages that build their content with JavaScript can look emptier than they do in a browser.
- The Popularity page needs the Tranco service to be online, and it allows only one request per second.
- It sends only a few requests per check. It's not a load tester and shouldn't be used to spam sites.
- It's only meant to run locally for now. Before putting it online I need to block requests to local/private addresses, otherwise someone could use it to poke around the server's network.

## Still to do

- check if a page contains a certain text
- save a list of favorite sites
- automatic checks every few minutes
- a chart for response times
- block local addresses and host it somewhere

Popularity data from [Tranco](https://tranco-list.eu). Time tracked with [Hackatime](https://hackatime.hackclub.com).
