"""P0.2: Sukanya Samriddhi (`ssy`) vanished from the live DB because myScheme stopped publishing it: the scraper
saved `not_found` and the refresh marked it inactive. Retained schemes survive that and load from the corpus."""
from backend.rag.store import MemoryStore
from ingest import refresh, retained
from tests.test_ingest import _write, raw_dir, raw_page  # noqa: F401 (raw_dir is a fixture)

NSI = "https://www.nsiindia.gov.in/InternalPage.aspx?Id_Pk=89"


def test_ssy_is_retained_with_an_official_non_myscheme_source():
    row = retained.retained()["ssy"]
    assert row["source_url"] == NSI and ".gov.in" in row["source_url"]
    assert "ssy" in open("ingest/seed_slugs.txt").read().split()


def test_load_puts_ssy_back_from_the_corpus_with_the_official_url():
    store = MemoryStore()
    assert retained.load(store, log=lambda *_: None)["ssy"] == "added"
    s = store.get_scheme("ssy")
    assert s["status"] == "active" and s["source_url"] == NSI and s["name"] == "Sukanya Samriddhi Yojana"
    assert any(c["scheme_id"] == s["id"] for c in store.chunks.values())     # searchable, not just a row


def test_refresh_does_not_mark_ssy_inactive_when_myscheme_says_not_found(raw_dir):
    store = MemoryStore()
    retained.load(store, log=lambda *_: None)
    _write(raw_dir, raw_page(slug="ssy", status="not_found"))     # what the scraper now saves for ssy
    out = refresh.run(["ssy"], store=store, fetch=False, log=lambda *_: None)
    assert out["inactive"] == 0
    assert store.get_scheme("ssy")["status"] == "active"


def test_load_reactivates_a_scheme_an_old_refresh_marked_inactive():
    store = MemoryStore()
    retained.load(store, log=lambda *_: None)
    store.mark_inactive(["ssy"])
    retained.load(store, log=lambda *_: None)
    assert store.get_scheme("ssy")["status"] == "active"


def test_finalize_never_marks_retained_inactive():
    store = MemoryStore()
    retained.load(store, log=lambda *_: None)
    refresh.finalize([], discovered=["pm-kisan"], store=store, log=lambda *_: None)   # ssy absent from discovery
    assert store.get_scheme("ssy")["status"] == "active"


def test_other_not_found_schemes_still_go_inactive(raw_dir):
    store = MemoryStore()
    _write(raw_dir, raw_page())
    refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)
    _write(raw_dir, raw_page(status="not_found"))
    assert refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)["inactive"] == 1
