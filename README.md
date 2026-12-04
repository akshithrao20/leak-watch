# Leak Watch

Check a list of companies (your vendors, partners or customers) against **public
ransomware leak-site trackers** and get a dated Markdown report in one command.

```bash
python -m leak_watch vendors.txt
```

> Personal portfolio project, built to practise threat-intelligence and third-party-risk
> work. It's not affiliated with any employer, and it uses only free, public sources.

## Why an analyst would use this

Third-party risk. When a ransomware group posts one of your vendors on its leak site,
**your** data may be in that leak: shared files, invoices, employee details, API keys.
Security and threat-intel teams check vendor lists against leak-site trackers by hand.
Leak Watch does the whole list in one run and records exactly what was found and where.

## What it checks

| Source | What it is | How it's used |
|---|---|---|
| [RansomLook](https://www.ransomlook.io) | Open-source tracker of ransomware leak-site posts | Main source. Free JSON API, no key |
| [ransomware.live](https://www.ransomware.live) | Tracker of ransomware groups and victims | Second source. Free API. If it's down, the report says so and the run continues |
| Hudson Rock (infostealer data) | Counts of infostealer-infected machines per domain | **Manual only.** Their free lookup blocks automated clients, and this tool doesn't try to get around that |

## Install

```bash
git clone https://github.com/<your-username>/leak-watch.git
cd leak-watch
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Use

Input is a text file, one company per line, with an optional domain after the last comma:

```text
# comments are fine
Example Corp, example.com
Contoso Ltd, contoso.com
Acme, Inc.            # a comma inside a name is fine: "Inc." isn't a domain
```

```bash
.venv/bin/python -m leak_watch examples/companies.txt              # report -> reports/
.venv/bin/python -m leak_watch vendors.local.txt --no-cache        # ignore cached answers
.venv/bin/python -m leak_watch vendors.local.txt --sources ransomlook
```

Keep real vendor lists in `*.local.txt` files. They're git-ignored, so they never land on GitHub.

## Sample report (from the example list)

```text
| Company             | Domain       | Result        | Groups  |
|---------------------|--------------|---------------|---------|
| Example Corp        | example.com  | Possible      | hellcat |
| Example Widgets Inc | example.org  | No public hit | -       |
| Contoso Ltd         | contoso.com  | No public hit | -       |
| Fabrikam Inc        | fabrikam.com | No public hit | -       |
```

Every report also lists which sources answered, a details table for each match
(date, group, post title, what it matched on) and a "what this can't see" section.

### Result meanings

- **HIT**: the company's domain or name is the title of a leak-site post.
- **Possible**: the name or domain only appears in *another* victim's description
  (often a customer or partner of that victim). Check it by hand.
- **No public hit**: every source that answered found nothing.
- **Check failed**: no source could answer for this company.

## How it works

```
companies.txt ─► cli.py ─► sources.py ─► http.py ─► public APIs
                              │             (cache, rate limit, retries)
                              ▼
                         report.py ─► reports/leak-watch-YYYY-MM-DD.md
```

- **Matching** (`sources.py`): trackers search titles *and* descriptions, so raw results
  are noisy. Each post is classified: the domain in the title (subdomains count,
  look-alikes such as `notacme.com` don't), the name in the title (legal suffixes like
  "Inc" and "LLC" are ignored, whole words only, and very short names must match
  exactly), or description-only, which becomes "Possible".
- **Caching** (`http.py`): every answer is saved in `.cache/` for 24 hours, so a second
  run the same day makes no network calls at all.
- **Rate limiting**: at most one request every 1.5 seconds per site.
- **Retries**: HTTP 429 and 5xx responses are retried up to 3 times. The tool waits as
  long as the server's `Retry-After` header asks (capped at 60 s), or 2 → 4 → 8 s.
  After that the source is marked failed for that company, and the run carries on.
- **Bad answers**: an HTML page where JSON was expected (a block page, or a moved
  endpoint) is treated as "source unavailable", never parsed as data.

## What it can't see

- Victims who paid, were never posted, or whose posts were removed before a tracker saw them.
- Private forums, Telegram channels, and private sales of access or data.
- Infostealer exposure (see above). Check that by hand.
- "No public hit" means "nothing in these sources today", not "not breached".

## Ethics and safety

- Uses **only** public tracker APIs. It never visits leak sites, Tor services or forums,
  and never downloads leaked data.
- Respects rate limits and bot checks. It doesn't try to evade them.
- The example input uses placeholder names only. Treat real results as leads to verify,
  not as proof of a breach.

## Tests

```bash
.venv/bin/python -m pytest
```

31 tests, all offline: a fake HTTP session plays back saved answers. They cover caching,
cache expiry, 429 retries, rate limiting, "endpoint gone" handling, matching rules (including
a regression test for a real bug where "Acme, Inc." made `inc.` look like a domain) and the report.

## Roadmap

- [ ] `--since` to show only posts newer than a date
- [ ] CSV/JSON output for SIEM ingestion
- [ ] Scheduled run with a diff against yesterday ("new hits only")
