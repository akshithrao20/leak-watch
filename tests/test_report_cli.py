from leak_watch.cli import check, read_companies
from leak_watch.report import CompanyResult, build
from leak_watch.sources import Hit
from tests.conftest import FakeResponse


def hit(match):
    return Hit("RansomLook", "fakegroup", "2026-11-28", "Example Widgets", "", match)


def test_status_rules():
    assert CompanyResult("A", "", hits=[hit("domain")], checked=["x"]).status == "HIT"
    assert CompanyResult("A", "", hits=[hit("description")], checked=["x"]).status == "Possible"
    assert CompanyResult("A", "", checked=["x"]).status == "No public hit"
    assert CompanyResult("A", "", failed={"x": "down"}).status == "Check failed"


def test_report_has_sections_and_limits():
    results = [
        CompanyResult("Example Widgets", "examplewidgets.test", hits=[hit("name")], checked=["ransomlook"]),
        CompanyResult("Contoso", "contoso.test", checked=["ransomlook"],
                      failed={"ransomware.live": "endpoint unavailable (HTTP 404)"}),
    ]
    md = build(results, "2026-12-04", ["ransomlook", "ransomware.live"])
    assert md.startswith("# Leak Watch report: 2026-12-04")
    assert "1 hit, 1 no public hit" in md
    assert "| ransomware.live | failed 1 of 2 (endpoint unavailable (HTTP 404)) |" in md
    assert "### Example Widgets (HIT)" in md
    assert "What this report can't see" in md
    assert md.index("Example Widgets | examplewidgets.test | HIT") < md.index("Contoso | contoso.test")


def test_pipe_in_names_does_not_break_table():
    md = build([CompanyResult("A|B", "", checked=["x"])], "2026-12-04", ["x"])
    assert "| A/B |" in md


def test_read_companies(tmp_path):
    p = tmp_path / "c.txt"
    p.write_text("# comment\nExample Widgets, ExampleWidgets.TEST\n\nContoso Ltd\nFabrikam, fabrikam.test  # note\n")
    assert read_companies(p) == [("Example Widgets", "examplewidgets.test"),
                                 ("Contoso Ltd", ""), ("Fabrikam", "fabrikam.test")]


def test_check_survives_a_failing_source(make_client):
    empty = {"groups": [], "markets": [], "posts": [], "leaks": [], "notes": []}
    client, _ = make_client([
        FakeResponse(data=empty),                    # ransomlook answers
        FakeResponse(404, content_type="text/html"),  # ransomware.live is down
    ])
    [r] = check([("Contoso", "")], client, ["ransomlook", "ransomware.live"])
    assert r.status == "No public hit"
    assert r.checked == ["ransomlook"]
    assert "404" in r.failed["ransomware.live"]


def test_comma_in_name_is_not_a_domain(tmp_path):
    p = tmp_path / "c.txt"
    p.write_text("Acme, Inc.\nAcme, Inc., acme.test\n")
    assert read_companies(p) == [("Acme, Inc.", ""), ("Acme, Inc.", "acme.test")]


def test_many_groups_are_shortened():
    hits = [Hit("RansomLook", f"g{i}", "", "t", "", "name") for i in range(8)]
    md = build([CompanyResult("A", "", hits=hits, checked=["x"])], "2026-12-04", ["x"])
    assert "g0, g1, g2, g3, g4 +3 more" in md
