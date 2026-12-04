# Leak Watch: plan (built Dec 3, 2026)

**What it does:** give it a list of companies, and it tells you which ones show up on
public ransomware leak-site trackers, as a dated Markdown report.

## Change from the first plan

On build day I tested every source before writing code:

| Source | Planned role | What I found | Final role |
|---|---|---|---|
| ransomware.live free API | Main source | `/v2/info` works, but every victim endpoint (`/v2/searchvictims/…`, `/v2/recentvictims`) returns an HTML 404 | Second source; the tool reports it as "unavailable" and keeps going |
| RansomLook (`/api/search?q=`) | Not planned | Works, free, no key; returns groups, posts, leaks and notes | **Main source** |
| Hudson Rock free infostealer lookup | Optional `--infostealer` flag | Behind a Cloudflare bot check | **Manual check only**; the tool doesn't try to bypass it |

Interview note: "I verified the APIs before coding, found the planned source was down,
switched the primary source, and designed for sources failing instead of assuming
they're always up."

## Files

```
leak_watch/
  cli.py       reads the input, runs the checks, writes the report
  sources.py   RansomLook + ransomware.live, plus match rules (domain / name / possible)
  http.py      cache (24 h), rate limit (1.5 s per site), retries (429/5xx, Retry-After)
  report.py    Markdown report: sources status, summary, details, limits
tests/         31 offline tests with a fake HTTP session and a made-up fixture
examples/      placeholder company list
```

## Build log

1. Probed the APIs (see the table above).
2. Wrote http → sources → report → cli.
3. Wrote the tests; all passed.
4. Real run on the example list: RansomLook answered, and ransomware.live was cleanly marked unavailable.
5. Real run on one recent leak-site victim. This **found a bug**: "Name, Inc." made
   "inc." the domain and matched hundreds of posts. Fixed it (a domain must look like a
   domain, and must match as a whole domain), added regression tests, and re-ran: one exact hit.

## Next

- Push to GitHub (`gh repo create`)
- LinkedIn demo post (Fri)
- Roadmap items in README
