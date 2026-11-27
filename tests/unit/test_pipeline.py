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
            links_to=sorted({lk.resolved_path for lk in [*n.links, *n.frontmatter_links] if lk.resolution == "note"})
            if n else [],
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


def test_deleted_and_recreated_frontmatter_target(vault_settings):
    """A person reached only through frontmatter is deleted, then created again."""
    vault = vault_settings.vault.path
    book = "Literature/Frontmatter only.md"
    person = vault / "Reference/Only Author.md"
    (vault / book).write_text('---\ntags: [literature/book]\nauthor: "[[Only Author]]"\n---\n# Summary\n- text\n', encoding="utf-8")
    person.write_text("---\ntags: [reference/people]\n---\n# Note\n- text\n", encoding="utf-8")
    entries, _ = pipeline.run(vault_settings, stored={})
    db = as_stored(entries)
    assert db[book].links_to == ["Reference/Only Author.md"] and db[book].unresolved_targets == []

    person.unlink()
    entries, _ = pipeline.run(vault_settings, stored=db)
    e = next(x for x in entries if x.path == book)
    assert e.status == "unchanged" and e.rebuild
    assert e.note.node.unresolved_targets == ["only author"]

    db = {p: s for p, s in db.items() if p != "Reference/Only Author.md"}
    db[book] = as_stored([e])[book]
    person.write_text("---\ntags: [reference/people]\n---\n# Note\n- text\n", encoding="utf-8")
    entries, _ = pipeline.run(vault_settings, stored=db)
    e = next(x for x in entries if x.path == book)
    assert e.status == "unchanged" and e.rebuild
    assert e.note.node.unresolved_targets == []
    assert e.note.frontmatter_links[0].resolved_path == "Reference/Only Author.md"


def test_full_rebuilds_unchanged_notes(vault_settings):
    entries, _ = pipeline.run(vault_settings, stored={})
    entries2, report = pipeline.run(vault_settings, stored=as_stored(entries), full=True)
    assert report.status == {"unchanged": len(entries)}
    assert report.rebuilt == len(entries)
    assert all(e.rebuild and e.note for e in entries2)


def test_report_counts_unknown_frontmatter(vault_settings):
    _, report = pipeline.run(vault_settings, stored={})
    # `parents` is not read for any entity, so it is reported.
    assert report.unknown_frontmatter["Evergreen.parents"] == 1


def test_report_times_each_step(vault_settings):
    _, report = pipeline.run(vault_settings, stored={}, timings={"read Neo4j state": 0.5})
    assert list(report.timings) == [
        "read Neo4j state", "scan vault", "build title index", "detect changes",
        "parse notes", "resolve links", "write notes.jsonl",
    ]
    assert all(v >= 0 for v in report.timings.values())
    text = (vault_settings.output_dir / "sync-run.md").read_text(encoding="utf-8")
    table = text.split("## Time\n\n", 1)[1].split("\n\n", 1)[0].splitlines()[2:]
    steps = [row.split("|")[1].strip() for row in table]
    assert steps == [*report.timings, "**total**"]
    total = float(table[-1].split("|")[2])
    assert abs(total - sum(report.timings.values())) < 0.001


def test_full_report_is_written_untruncated(vault_settings):
    _, report = pipeline.run(vault_settings, stored={})
    text = (vault_settings.output_dir / "sync-run.md").read_text(encoding="utf-8")
    assert text == report.markdown()
    assert text.startswith(f"# Sync run\n\nVault: `{vault_settings.vault.path}`\n")
    assert "… and" not in text
    for title in ("## Files", "## Notes", "## Links", "## Dropped link targets", "## Unknown inline keys", "## Time"):
        assert f"\n{title}" in text
    assert all(f"| {p} |" in text for p in report.links.dropped_targets)
    # The terminal output stays plain text and cuts long lists.
    assert report.lines(max_items=1) != report.lines(max_items=None)
    assert "see sync-run.md" in "\n".join(report.lines(max_items=1))
    assert "#evergreen/&lt;subtype&gt; tag" in text  # escaped, so Markdown viewers keep it