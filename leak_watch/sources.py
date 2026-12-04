"""Data sources. Each one takes (client, name, domain) and returns a list of Hit.

A "hit" means the company name or domain appears on a ransomware leak-site post that a
public tracker has recorded. Matching is careful on purpose: a search for "Acme" also
returns posts that only *mention* acme in their description, and those are reported as
"possible" rather than as hits.
"""
import re
from dataclasses import dataclass
from urllib.parse import quote

from .http import SourceError

LEGAL_SUFFIXES = {"inc", "llc", "ltd", "limited", "corp", "corporation", "co", "company",
                  "gmbh", "plc", "sa", "ag", "bv", "srl", "pty", "group", "holdings"}
MIN_NAME_LEN = 4  # shorter names ("AT", "GE") match too much text to trust


@dataclass
class Hit:
    source: str
    group: str
    date: str
    title: str
    description: str
    match: str  # "domain", "name" or "description" (= possible match only)


DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*\.[a-z]{2,}$")


def is_domain(text):
    """True for 'acme.com' or 'mail.acme.co.uk'; False for 'inc.', 'Acme Corp' or ''."""
    return bool(DOMAIN_RE.match((text or "").strip().lower()))


def _has_domain(text, domain):
    # whole-domain match: "acme.com" matches "acme.com" and "portal.acme.com", never "notacme.com"
    return bool(re.search(rf"(?<![a-z0-9-]){re.escape(domain)}(?![a-z0-9-])", text))


def normalize(text):
    words = re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split()
    return " ".join(w for w in words if w not in LEGAL_SUFFIXES)


def classify(title, description, name, domain, post_domain=""):
    """How strongly does a leak post match this company? Returns None if it doesn't."""
    title_l, desc_l = (title or "").lower(), (description or "").lower()
    domain = (domain or "").lower().strip()
    if not is_domain(domain):
        domain = ""
    if domain and (_has_domain(title_l, domain) or domain == (post_domain or "").lower().strip()):
        return "domain"
    n = normalize(name)
    if n:
        t = normalize(title)
        if t == n or (len(n) >= MIN_NAME_LEN and re.search(rf"\b{re.escape(n)}\b", t)):
            return "name"
    if domain and _has_domain(desc_l, domain):
        return "description"
    if n and len(n) >= MIN_NAME_LEN and re.search(rf"\b{re.escape(n)}\b", normalize(description)):
        return "description"
    return None


def _queries(name, domain):
    qs = [q for q in (domain if is_domain(domain) else "", name) if q]
    return list(dict.fromkeys(qs))  # drop duplicates, keep order


def _collect(source, posts, name, domain, fields):
    hits, seen = [], set()
    for p in posts or []:
        title = p.get(fields["title"]) or ""
        desc = p.get("description") or ""
        match = classify(title, desc, name, domain, p.get("domain") or "")
        if not match:
            continue
        group = p.get(fields["group"]) or "unknown"
        key = (group, title.lower())
        if key in seen:
            continue
        seen.add(key)
        hits.append(Hit(source, group, str(p.get(fields["date"]) or "")[:10], title,
                        desc[:300], match))
    return hits


def ransomlook(client, name, domain):
    """RansomLook (ransomlook.io): free, no key. GET /api/search?q=<text>."""
    posts = []
    for q in _queries(name, domain):
        data = client.get_json(f"https://www.ransomlook.io/api/search?q={quote(q)}") or {}
        posts += data.get("posts", [])
    return _collect("RansomLook", posts, name, domain,
                    {"title": "post_title", "group": "group_name", "date": "discovered"})


def ransomware_live(client, name, domain):
    """ransomware.live free API: GET /v2/searchvictims/<keyword>."""
    posts = []
    for q in _queries(name, domain):
        data = client.get_json(f"https://api.ransomware.live/v2/searchvictims/{quote(q)}")
        if isinstance(data, dict):  # some versions wrap the list
            data = data.get("victims") or data.get("results") or []
        posts += data or []
    # field names differ between API versions, so normalise them first
    for p in posts:
        p.setdefault("victim", p.get("post_title"))
        p.setdefault("group", p.get("group_name"))
        p.setdefault("attackdate", p.get("discovered"))
    return _collect("ransomware.live", posts, name, domain,
                    {"title": "victim", "group": "group", "date": "attackdate"})


SOURCES = {"ransomlook": ransomlook, "ransomware.live": ransomware_live}

__all__ = ["Hit", "SourceError", "SOURCES", "classify", "normalize"]
