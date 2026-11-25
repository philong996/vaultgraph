"""End-to-end Phase 1 sync on a copy of the fixture vault, with Neo4j state faked
from the previous run's output (what the Phase 2 loader will store)."""

import json
import os
import shutil
import time

import pytest

from vaultgraph.models.domain import StoredNote
from vaultgraph.sync import pipeline
from tests.conftest import FIXTURE_VAULT


@pytest.fixture
def vault_settings(settings, tmp_path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE_VAULT, vault)
    return settings.model_copy(update={
        "vault": settings.vault.model_copy(update={"path": vault}),
        "output_dir": tmp_path / "out",
    })


def as_stored(entries) -> dict[str, StoredNote]:
    out = {}
    for e in entries:
        if e.status == "removed":
            continue
        n = e.note
        out[e.path] = StoredNote(
            path=e.path, mtime=e.mtime, body_hash=e.body_hash,
            title_key=n.node.title_key if n else None,
            unresolved_targets=n.node.unresolved_targets if n else [],
            links_to=sorted({lk.resolved_path for lk in n.links if lk.resolution == "note"}) if n else [],
        )
    return out


def touch(path):
    t = time.time() + 10
    os.utime(path, (t, t))


def test_first_run_everything_new(vault_settings):
    entries, report = pipeline.run(vault_settings, stored={})
    assert report.status["new"] == len(entries) == report.files["note"]
    assert all(e.rebuild and e.note for e in entries)
    lines = (vault_settings.output_dir / "notes.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(entries)
    first = json.loads(lines[0])
    assert first["status"] == "new" and "note" in first
    assert report.unknown_fields == {"inspired-by": 1}


def test_second_run_changes_nothing(vault_settings):
    entries, _ = pipeline.run(vault_settings, stored={})
    entries2, report = pipeline.run(vault_settings, stored=as_stored(entries))
    assert report.status == {"unchanged": len(entries)}
    assert report.rebuilt == 0
    assert all(e.note is None for e in entries2)  # nothing was even read


def test_touched_but_identical_is_unchanged(vault_settings):
    entries, _ = pipeline.run(vault_settings, stored={})
    touch(vault_settings.vault.path / "Evergreen/Photosynthesis.md")
    entries2, report = pipeline.run(vault_settings, stored=as_stored(entries))
    e = next(x for x in entries2 if x.path == "Evergreen/Photosynthesis.md")
    assert e.status == "unchanged" and not e.rebuild and e.note is not None
    assert report.rebuilt == 0


def test_modified_new_removed_and_affected(vault_settings):
    vault = vault_settings.vault.path
    entries, _ = pipeline.run(vault_settings, stored={})
    db = as_stored(entries)

    kin = vault / "Evergreen/Photosynthesis.md"
    kin.write_text(kin.read_text(encoding="utf-8").replace("[[Glucose]]", "[[Sugar]]"), encoding="utf-8")
    touch(kin)
    # The synthetic note links to [[Concept To Research Later]], which now gets written.
    (vault / "Evergreen/Concept To Research Later.md").write_text("# Notes\n- now exists\n", encoding="utf-8")
    # Recipe note embeds Kitchen stations; remove Kitchen stations.
    (vault / "Evergreen/Kitchen stations.md").unlink()

    entries2, report = pipeline.run(vault_settings, stored=db)
    assert len({e.path for e in entries2}) == len(entries2)  # one entry per note
    by = {e.path: e for e in entries2}
    assert by["Evergreen/Photosynthesis.md"].status == "modified"
    assert by["Evergreen/Concept To Research Later.md"].status == "new"
    assert by["Evergreen/Kitchen stations.md"].status == "removed"

    syn = by["Evergreen/Synthetic - Parser edge cases.md"]
    assert syn.status == "unchanged" and syn.rebuild
    assert "concept to research later" not in syn.note.node.unresolved_targets

    ev = by["Evergreen/Recipe note.md"]
    assert ev.status == "unchanged" and ev.rebuild
    assert "kitchen stations" in ev.note.node.unresolved_targets

    assert report.status["modified"] == 1 and report.status["new"] == 1 and report.status["removed"] == 1
    assert report.rebuilt == 2 + report.affected


def test_chapter_role_from_has_chapter(vault_settings):
    entries, _ = pipeline.run(vault_settings, stored={})
    by = {e.path: e.note for e in entries}
    ch2 = by["Literature/The Home Garden - Mai Le and Sam Ortiz - Chapter 2 Soil Preparation.md"]
    assert ch2.node.role == "chapter"
    assert ch2.node.chapter_number == 2  # position of its has_chapter field in the parent


def test_report_counts_unknown_frontmatter(vault_settings):
    _, report = pipeline.run(vault_settings, stored={})
    # `parents` is not read for any entity, so it is reported.
    assert report.unknown_frontmatter["Evergreen.parents"] == 1


def test_full_report_is_written_untruncated(vault_settings):
    _, report = pipeline.run(vault_settings, stored={})
    text = (vault_settings.output_dir / "report.txt").read_text(encoding="utf-8")
    assert text.startswith(f"Vault {vault_settings.vault.path}\n")
    assert "… and" not in text
    assert text.splitlines()[1:] == report.lines(max_items=None)
    assert all(str(p) in text for p in report.links.dropped_targets)
    assert report.lines(max_items=1) != report.lines(max_items=None)
