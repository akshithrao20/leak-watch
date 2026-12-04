from leak_watch.sources import classify, normalize, ransomlook, ransomware_live
from tests.conftest import FakeResponse, load_fixture


def test_normalize_drops_legal_suffixes():
    assert normalize("Example Widgets, Inc.") == "example widgets"
    assert normalize("Contoso Holdings LLC") == "contoso"


def test_classify_domain_in_title():
    assert classify("examplewidgets.test", "", "Example Widgets", "examplewidgets.test") == "domain"


def test_classify_domain_field():
    assert classify("EW", "", "Example Widgets", "examplewidgets.test",
                    post_domain="examplewidgets.test") == "domain"


def test_classify_name_in_title():
    assert classify("Example Widgets Inc.", "", "Example Widgets Inc", "") == "name"


def test_classify_description_only_is_possible():
    assert classify("Sample Logistics", "customers include Example Widgets", "Example Widgets", "") == "description"


def test_classify_short_name_no_false_positive():
    # "Abc" is too short to trust inside another title
    assert classify("Abc Dental Group", "", "Abc", "") is None
    # but an exact match still counts
    assert classify("ABC Inc", "", "Abc", "") == "name"


def test_classify_no_partial_word_match():
    assert classify("Contosomatic Labs", "", "Contoso", "") is None


def test_ransomlook_source(make_client):
    data = load_fixture("ransomlook_search.json")
    client, session = make_client([FakeResponse(data=data), FakeResponse(data=data)])
    hits = ransomlook(client, "Example Widgets Inc", "examplewidgets.test")
    assert len(session.calls) == 2  # domain, then name
    assert "q=examplewidgets.test" in session.calls[0]
    by_title = {h.title: h for h in hits}
    assert by_title["examplewidgets.test"].match == "domain"
    assert by_title["Example Widgets Inc."].match == "name"
    assert by_title["Sample Logistics LLC"].match == "description"
    assert "Unrelated Bakery" not in by_title
    assert len(hits) == 3  # duplicates across the two queries are dropped
    assert by_title["examplewidgets.test"].date == "2026-11-28"


def test_ransomlook_no_hit(make_client):
    empty = {"groups": [], "markets": [], "posts": [], "leaks": [], "notes": []}
    client, _ = make_client([FakeResponse(data=empty)])
    assert ransomlook(client, "Nothing Here", "") == []


def test_ransomware_live_maps_fields(make_client):
    data = [{"victim": "Example Widgets", "group": "fakegroup", "attackdate": "2026-11-01",
             "domain": "examplewidgets.test", "description": ""}]
    client, _ = make_client([FakeResponse(data=data)])
    hits = ransomware_live(client, "Example Widgets", "")
    assert hits[0].group == "fakegroup" and hits[0].match == "name"


def test_is_domain():
    from leak_watch.sources import is_domain
    assert is_domain("acme.com") and is_domain("mail.acme.co.uk") and is_domain("Acme.COM")
    assert not is_domain("inc.") and not is_domain("Acme Corp") and not is_domain("") and not is_domain("com")


def test_bogus_domain_never_matches():
    # regression: "Acme, Inc." once made "inc." the domain and matched every "... Inc." post
    assert classify("AbbVie Inc.", "", "Acme", "inc.") is None


def test_domain_must_match_whole():
    assert classify("notacme.com", "", "Zeta", "acme.com") is None
    assert classify("portal.acme.com leak", "", "Zeta", "acme.com") == "domain"
    assert classify("acme.com", "", "Zeta", "acme.com") == "domain"
