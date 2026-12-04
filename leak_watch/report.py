"""Turn check results into a dated Markdown report."""
from dataclasses import dataclass, field

LIMITS = """## What this report can't see

- **Only public leak-site posts that these trackers recorded.** Victims who paid, were
  never posted, or were posted and quickly removed won't show up.
- **No private channels:** closed forums, Telegram groups, private sales of access or data.
- **Names are matched as text.** A "possible" match only *mentions* the company in another
  victim's description (often a customer or partner). Check it by hand.
- **Infostealer exposure is not checked automatically.** Hudson Rock's free lookup blocks
  automated clients, so look up each domain by hand on hudsonrock.com's free tools.
- "No public hit" means "nothing found in these sources today", not "not breached".
"""


@dataclass
class CompanyResult:
    name: str
    domain: str
    hits: list = field(default_factory=list)
    failed: dict = field(default_factory=dict)  # source -> error text
    checked: list = field(default_factory=list)  # sources that answered

    @property
    def status(self):
        if any(h.match != "description" for h in self.hits):
            return "HIT"
        if self.hits:
            return "Possible"
        if not self.checked:
            return "Check failed"
        return "No public hit"


def _cell(text):
    return (text or "").replace("|", "/").replace("\n", " ").strip()


def build(results, run_date, source_names):
    lines = [f"# Leak Watch report: {run_date}", ""]
    counts = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    order = ["HIT", "Possible", "No public hit", "Check failed"]
    lines.append(f"Checked **{len(results)}** companies: "
                 + ", ".join(f"{counts[s]} {s.lower()}" for s in order if s in counts) + ".")
    lines += ["", "## Sources", "", "| Source | Status |", "|---|---|"]
    for s in source_names:
        failed = [r.failed[s] for r in results if s in r.failed]
        if not failed:
            lines.append(f"| {s} | answered all {len(results)} checks |")
        else:
            lines.append(f"| {s} | failed {len(failed)} of {len(results)} ({_cell(failed[0])}) |")

    lines += ["", "## Summary", "", "| Company | Domain | Result | Groups |", "|---|---|---|---|"]
    for r in sorted(results, key=lambda r: order.index(r.status)):
        groups = sorted({h.group for h in r.hits})
        groups = ", ".join(groups[:5]) + (f" +{len(groups) - 5} more" if len(groups) > 5 else "") or "-"
        lines.append(f"| {_cell(r.name)} | {_cell(r.domain) or '-'} | {r.status} | {_cell(groups)} |")

    flagged = [r for r in results if r.hits]
    if flagged:
        lines += ["", "## Details"]
        for r in flagged:
            lines += ["", f"### {r.name} ({r.status})", "",
                      "| Date | Group | Post title | Matched on | Source |", "|---|---|---|---|---|"]
            for h in sorted(r.hits, key=lambda h: h.date, reverse=True):
                lines.append(f"| {h.date or '?'} | {_cell(h.group)} | {_cell(h.title)} | "
                             f"{h.match} | {h.source} |")
    lines += ["", LIMITS]
    return "\n".join(lines)
