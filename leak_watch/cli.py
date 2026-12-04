"""Command line: python -m leak_watch companies.txt [--out reports] [--no-cache]"""
import argparse
import datetime as dt
import os
import sys

from .http import HttpClient, SourceError
from .report import CompanyResult, build
from .sources import SOURCES, is_domain


def read_companies(path):
    """One company per line: 'Name, domain' (domain optional). '#' starts a comment."""
    companies = []
    with open(path) as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            # the domain is whatever follows the LAST comma, but only if it looks like one;
            # otherwise the comma belongs to the name ("Acme, Inc.")
            name, _, domain = line.rpartition(",")
            if name and is_domain(domain):
                companies.append((name.strip(), domain.strip().lower()))
            else:
                companies.append((line, ""))
    return companies


def check(companies, client, source_names, progress=None):
    results = []
    for i, (name, domain) in enumerate(companies, 1):
        r = CompanyResult(name, domain)
        for s in source_names:
            try:
                r.hits += SOURCES[s](client, name, domain)
                r.checked.append(s)
            except SourceError as e:
                r.failed[s] = str(e)
        if progress:
            progress(f"[{i}/{len(companies)}] {name}: {r.status}")
        results.append(r)
    return results


def main(argv=None):
    p = argparse.ArgumentParser(prog="leak-watch",
                                description="Check companies against public ransomware leak-site trackers.")
    p.add_argument("input", help="text file: one 'Company Name, domain.com' per line")
    p.add_argument("--out", default="reports", help="folder for the Markdown report")
    p.add_argument("--no-cache", action="store_true", help="ignore cached answers")
    p.add_argument("--sources", default=",".join(SOURCES),
                   help=f"comma list from: {', '.join(SOURCES)}")
    a = p.parse_args(argv)

    names = [s.strip() for s in a.sources.split(",") if s.strip()]
    unknown = [s for s in names if s not in SOURCES]
    if unknown:
        p.error(f"unknown source(s): {', '.join(unknown)}")
    companies = read_companies(a.input)
    if not companies:
        p.error("no companies found in the input file")

    client = HttpClient(use_cache=not a.no_cache)
    results = check(companies, client, names, progress=lambda m: print(m, file=sys.stderr))

    today = dt.date.today().isoformat()
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"leak-watch-{today}.md")
    with open(path, "w") as f:
        f.write(build(results, today, names))
    hits = sum(r.status == "HIT" for r in results)
    print(f"Report: {path} ({hits} hit(s) in {len(results)} companies)")
    return 0
