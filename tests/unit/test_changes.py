from datetime import datetime, timedelta, timezone
from pathlib import Path

from vaultgraph.models.domain import StoredNote
from vaultgraph.ingestion import changes
from vaultgraph.ingestion.scanner import VaultFile

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def vf(path, mtime=T0):
    return VaultFile(path, Path("/dev/null"), "note", mtime)


def stored(path, mtime=T0, body_hash="h", unresolved=(), links_to=()):
    return StoredNote(path=path, mtime=mtime, body_hash=body_hash,
                      unresolved_targets=list(unresolved), links_to=list(links_to))


def test_plan_new_touched_skipped_removed():
    files = [vf("E/a.md"), vf("E/b.md", T0 + timedelta(seconds=5)), vf("E/new.md")]
    db = {p.path: p for p in [stored("E/a.md"), stored("E/b.md"), stored("E/gone.md")]}
    p = changes.plan(files, db)
    assert p.new == ["E/new.md"]
    assert p.touched == ["E/b.md"]
    assert p.skipped == ["E/a.md"]
    assert p.removed == ["E/gone.md"]


def test_full_touches_everything():
    files = [vf("E/a.md")]
    p = changes.plan(files, {"E/a.md": stored("E/a.md")}, full=True)
    assert p.touched == ["E/a.md"] and p.skipped == []


def test_affected_by_new_and_removed_notes():
    files = [vf("E/a.md"), vf("E/b.md"), vf("E/c.md"), vf("E/New Note.md")]
    db = {
        "E/a.md": stored("E/a.md", unresolved=["new note"]),  # waits for the new note
        "E/b.md": stored("E/b.md", links_to=["E/gone.md"]),  # linked to the removed one
        "E/c.md": stored("E/c.md", unresolved=["other"]),
        "E/gone.md": stored("E/gone.md"),
    }
    p = changes.plan(files, db)
    assert p.affected == ["E/a.md", "E/b.md"]
    assert p.to_parse == ["E/New Note.md", "E/a.md", "E/b.md"]


def test_path_form_unresolved_target_matches_new_note():
    files = [vf("E/a.md"), vf("Evergreen/X.md")]
    db = {"E/a.md": stored("E/a.md", unresolved=["evergreen/x"])}
    assert changes.plan(files, db).affected == ["E/a.md"]


def test_classify_by_hash():
    db = {"E/a.md": stored("E/a.md", body_hash="old")}
    p = changes.plan([vf("E/a.md", T0 + timedelta(seconds=1)), vf("E/n.md")], db)
    assert changes.classify("E/a.md", "old", p, db) == "unchanged"  # touched, same content
    assert changes.classify("E/a.md", "new", p, db) == "modified"
    assert changes.classify("E/n.md", "x", p, db) == "new"
