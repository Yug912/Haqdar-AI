"""P0.1: automatic passes must never overwrite criteria a person wrote (manual-draft, human, admin-edit)."""
import pytest

from backend.rag.store import MemoryStore, set_store
from ingest import criteria_batch, refresh
from tests.test_ingest import _write, raw_dir, raw_page  # noqa: F401 (raw_dir is a fixture)

DRAFT = {"states": ["ALL"], "occupation": ["farmer"], "_extracted_by": "manual-draft"}


@pytest.fixture()
def mem():
    s = MemoryStore()
    set_store(s)
    yield s
    set_store(None)


def _add(store, slug, criteria, verification="auto"):
    store.upsert_scheme({"slug": slug, "name": slug, "state": "ALL", "criteria": criteria,
                         "verification": verification})


@pytest.mark.parametrize("by", ["manual-draft", "human", "admin-edit"])
def test_criteria_batch_skips_hand_written_criteria(mem, by):
    _add(mem, "hand", {"states": ["ALL"], "_extracted_by": by})
    _add(mem, "tags", {"states": ["ALL"], "_extracted_by": "myscheme_tags+regex"})
    _add(mem, "done", {"states": ["ALL"], "_extracted_by": "myscheme_tags+llm"})
    _add(mem, "ver", {"states": ["ALL"], "_extracted_by": "regex"}, verification="verified")
    assert [s["slug"] for s in criteria_batch.todo()] == ["tags"]


def test_refresh_keeps_manual_draft_when_page_changes(raw_dir):
    store = MemoryStore()
    _write(raw_dir, raw_page())
    refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)
    store.set_criteria("pm-kisan", dict(DRAFT))
    _write(raw_dir, raw_page(benefits="Financial benefit of Rs. 8000 per annum."))   # content changed
    assert refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)["updated"] == 1
    assert store.get_scheme("pm-kisan")["criteria"]["_extracted_by"] == "manual-draft"


def test_refresh_keeps_manual_draft_when_tags_arrive(raw_dir, monkeypatch):
    store = MemoryStore()
    _write(raw_dir, raw_page())
    refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)
    store.set_criteria("pm-kisan", dict(DRAFT))
    # official tags show up later for an unchanged page: the draft still wins
    monkeypatch.setattr(refresh, "official_info", lambda slug: {"listing": {"filters": {}}, "tags": {"gender": ["Female"]}})
    refresh.run(["pm-kisan"], store=store, fetch=False, log=lambda *_: None)
    assert store.get_scheme("pm-kisan")["criteria"] == DRAFT
