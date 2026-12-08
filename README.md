# Website Tracker

A small Flask app I made to check if a website is up and how fast it is. You type in some links and it tells you the status, the response time, and a few other things like when the SSL certificate expires.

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

You can also use it from the terminal if you only want the basic check:

```
python main.py example.com github.com
```

## What's in it

The site has three pages.

**Check** (the main page): paste one link per line. For each one it shows UP, REDIRECT, BLOCKED or DOWN, the status code, how long it took, and a short explanation of what that means. I separated BLOCKED from DOWN because some sites return 403 when they don't like bots, and that doesn't mean the site is actually broken.

**Performance analysis**: for one link, it measures DNS, TCP connect, TLS handshake, time to first byte and total load time. It also looks at page size, compression, redirects, caching, HTTPS, security headers and how many days are left on the SSL certificate. At the end it gives a score out of 100. The score is just my own rough system (good = 1 point, warning = half, bad = 0), so don't take it too seriously.

**History**: every check from the main page gets saved in `results.csv`. This page shows uptime percentage and average response time for each site, plus the last 20 checks.

## Files

- `main.py` does the basic status check and works on its own in the terminal
- `analyze.py` does the performance analysis
- `app.py` is the Flask app
- `start.bat` is the Windows launcher

## Things to know

- Sites behind Cloudflare or similar can block the request. The tool just reports that as BLOCKED, it doesn't try to get around it.
- The numbers come from a single request from my own computer, so they change depending on your connection and the time of day. They are a snapshot, not a real benchmark.
- It sends one request per check. It's not a load tester and shouldn't be used to spam sites.
- It's only meant to run locally for now. Before putting it online I need to block requests to local/private addresses, otherwise someone could use it to poke around the server's network.

## Still to do

- check if a page contains a certain text
- save a list of favorite sites
- automatic checks every few minutes
- a chart for response times
- block local addresses and host it somewhere

Time tracked with [Hackatime](https://hackatime.hackclub.com).
