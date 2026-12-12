"""Sync the fixture vault into a throwaway Neo4j."""

from __future__ import annotations

import os
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from vaultgraph.ingestion import loader, rows
from vaultgraph.graph.client import GraphClient
from vaultgraph.ingestion.rows import LoadPlan
from vaultgraph.features import graph_health
from vaultgraph.ingestion import parse
from vaultgraph.ingestion import sync as runner

pytestmark = pytest.mark.integration

_clock = [0]


def touch(path: Path) -> None:
    """Move the file's mtime forward, so sync sees the change whatever the file system's resolution."""
    _clock[0] += 10
    t = path.stat().st_mtime + _clock[0]
    os.utime(path, (t, t))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    touch(path)


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path.name}"
    write(path, text.replace(old, new))


def sync(settings, **kw) -> runner.SyncResult:
    return runner.run(settings, **kw)


def snapshot(db) -> tuple[dict, set]:
    """Nodes and edges, without `synced_at`, comparable across loads."""
    nodes = {}
    for r in db.execute_query("MATCH (n:Note) RETURN n.path AS path, labels(n) AS labels, properties(n) AS props").records:
        props = {k: (tuple(v) if isinstance(v, list) else v) for k, v in r["props"].items() if k != "synced_at"}
        nodes[r["path"]] = (tuple(sorted(r["labels"])), tuple(sorted(props.items(), key=lambda kv: kv[0])))
    edges = set()
    for r in db.execute_query(
        "MATCH (a:Note)-[r]->(b:Note) RETURN a.path AS a, type(r) AS t, b.path AS b, properties(r) AS p"
    ).records:
        props = tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in r["p"].items()))
        edges.add((r["a"], r["t"], r["b"], props))
    return nodes, edges


def node(db, path: str) -> dict | None:
    recs = db.execute_query("MATCH (n:Note {path: $p}) RETURN labels(n) AS labels, properties(n) AS props", p=path).records
    return {"labels": set(recs[0]["labels"]), **recs[0]["props"]} if recs else None


def out_edges(db, path: str) -> set[tuple[str, str]]:
    recs = db.execute_query("MATCH (:Note {path: $p})-[r]->(b:Note) RETURN type(r) AS t, b.path AS b", p=path).records
    return {(r["t"], r["b"]) for r in recs}


def test_first_sync_matches_the_parsed_vault_and_passes_checks(vault_settings, db):
    result = sync(vault_settings)
    # What the rows say should be loaded, from an independent offline parse.
    entries, _ = parse.run(vault_settings, {}, output=vault_settings.output_dir / "offline.jsonl")
    plan = rows.plan(entries)
    nodes, edges = snapshot(db)
    assert len(nodes) == len(plan.nodes) == result.report.files["note"]
    assert Counter(e[1] for e in edges) == Counter(e["type"] for e in plan.edges)
    assert result.load.edges == len(plan.edges)
    with GraphClient(vault_settings.neo4j) as g:
        s = graph_health.collect(g, vault_settings)
    assert {name: rows_ for name, rows_ in s.checks.items() if rows_} == {}
    assert s.totals["notes"] == len(nodes)


def test_second_sync_writes_nothing(vault_settings, db):
    sync(vault_settings)
    before = snapshot(db)
    synced = {r["p"]: r["s"] for r in db.execute_query("MATCH (n:Note) RETURN n.path AS p, n.synced_at AS s").records}
    result = sync(vault_settings)
    assert result.load.upserted == result.load.deleted == result.load.edges == 0
    assert snapshot(db) == before
    after = {r["p"]: r["s"] for r in db.execute_query("MATCH (n:Note) RETURN n.path AS p, n.synced_at AS s").records}
    assert after == synced  # not even synced_at changed


def test_touched_file_updates_mtime_only(vault_settings, db):
    path = "Evergreen/Photosynthesis.md"
    sync(vault_settings)
    edges = out_edges(db, path)
    old_mtime = node(db, path)["mtime"]
    touch(vault_settings.vault.path / path)
    r = sync(vault_settings)
    assert (r.load.upserted, r.load.rebuilt) == (1, 0)
    assert node(db, path)["mtime"] != old_mtime
    assert out_edges(db, path) == edges
    assert sync(vault_settings).load.upserted == 0  # skipped next time


def test_edited_links_replace_old_edges(vault_settings, db):
    path = "Evergreen/Recipe note.md"
    sync(vault_settings)
    assert ("LINKS_TO", "Evergreen/Kitchen stations.md") in out_edges(db, path)
    write(vault_settings.vault.path / "Evergreen/Sugar.md", "---\ntags: [evergreen/concept]\n---\n# Notes\n- sweet\n")
    edit(vault_settings.vault.path / path, "![[Kitchen stations#Notes|no-heading]]", "[[Sugar]]")
    sync(vault_settings)
    after = out_edges(db, path)
    assert ("LINKS_TO", "Evergreen/Sugar.md") in after
    assert ("LINKS_TO", "Evergreen/Kitchen stations.md") not in after


def test_new_note_resolves_waiting_links(vault_settings, db):
    waiting = "Evergreen/Synthetic - Parser edge cases.md"
    sync(vault_settings)
    assert "concept to research later" in node(db, waiting)["unresolved_targets"]
    write(vault_settings.vault.path / "Evergreen/Concept To Research Later.md", "# Notes\n- now exists\n")
    sync(vault_settings)
    assert "concept to research later" not in node(db, waiting)["unresolved_targets"]
    assert ("LINKS_TO", "Evergreen/Concept To Research Later.md") in out_edges(db, waiting)


def test_deleted_note_becomes_unresolved(vault_settings, db):
    sync(vault_settings)
    assert ("LINKS_TO", "Evergreen/Kitchen stations.md") in out_edges(db, "Evergreen/Recipe note.md")
    (vault_settings.vault.path / "Evergreen/Kitchen stations.md").unlink()
    sync(vault_settings)
    assert node(db, "Evergreen/Kitchen stations.md") is None
    assert "kitchen stations" in node(db, "Evergreen/Recipe note.md")["unresolved_targets"]


def test_person_reached_only_by_author_deleted_and_created_again(vault_settings, db):
    vault = vault_settings.vault.path
    book, person = "Literature/Frontmatter only.md", vault / "Reference/Only Author.md"
    person_text = "---\ntags: [reference/people]\n---\n# Note\n- text\n"
    write(vault / book, '---\ntags: [literature/book]\nauthor: "[[Only Author]]"\n---\n# Summary\n- text\n')
    write(person, person_text)
    sync(vault_settings)
    expected = {("AUTHORED_BY", "Reference/Only Author.md"), ("LINKS_TO", "Reference/Only Author.md")}
    assert out_edges(db, book) == expected

    person.unlink()
    sync(vault_settings)
    assert out_edges(db, book) == set()
    assert node(db, book)["unresolved_targets"] == ["only author"]

    write(person, person_text)
    sync(vault_settings)
    assert out_edges(db, book) == expected
    assert node(db, book)["unresolved_targets"] == []


def test_renamed_note(vault_settings, db):
    vault = vault_settings.vault.path
    sync(vault_settings)
    (vault / "Evergreen/Kitchen stations.md").rename(vault / "Evergreen/Kitchen zones.md")
    touch(vault / "Evergreen/Kitchen zones.md")
    sync(vault_settings)
    assert node(db, "Evergreen/Kitchen stations.md") is None
    assert node(db, "Evergreen/Kitchen zones.md")["title"] == "Kitchen zones"
    assert "kitchen stations" in node(db, "Evergreen/Recipe note.md")["unresolved_targets"]
    nodes, edges = snapshot(db)
    assert all(a in nodes and b in nodes for a, _, b, _ in edges)


def test_retag_literature_to_evergreen_keeps_algorithm_properties(vault_settings, db):
    path = "Literature/Zero Waste Kitchen Tips.md"
    sync(vault_settings)
    assert node(db, path)["source_url"]
    db.execute_query("MATCH (n:Note {path: $p}) SET n.pagerank = 0.5", p=path)
    edit(vault_settings.vault.path / path, "- literature/article", "- evergreen/concept")
    sync(vault_settings)
    n = node(db, path)
    assert n["labels"] == {"Note", "Evergreen"}
    assert "source_url" not in n and "source_title" not in n
    assert n["pagerank"] == 0.5


def test_removed_vocabulary_key_and_full_sync(vault_settings, db):
    sync(vault_settings)
    count = lambda: db.execute_query("MATCH ()-[r:BELONG_TO]->() RETURN count(r) AS c").records[0]["c"]
    assert count() > 0
    relations = vault_settings.relations.model_copy(
        update={"vocabulary": [v for v in vault_settings.relations.vocabulary if v != "belong-to"]}
    )
    sync(vault_settings.model_copy(update={"relations": relations}), full=True)
    assert count() == 0


def test_missing_endpoint_rolls_back(vault_settings, db):
    sync(vault_settings)
    before = snapshot(db)
    src = next(iter(before[0]))
    bad = LoadPlan(
        delete=["Evergreen/Recipe note.md"],
        nodes=[rows.node_row(parse.parse_file(_vault_file(vault_settings, src), vault_settings).node)],
        rebuild=[src],
        edges=[{"src": src, "type": "LINKS_TO", "dst": "Evergreen/Nowhere.md", "props": {"count": 1, "sections": []}}],
    )
    with GraphClient(vault_settings.neo4j) as g, pytest.raises(loader.LoadError):
        loader.load(g, bad)
    assert snapshot(db) == before


def _vault_file(settings, path):
    from vaultgraph.ingestion.scanner import scan

    return next(f for f in scan(settings.vault.path, settings.vault.include_folders, settings.vault.exclude) if f.path == path)


def test_empty_vault_is_stopped_by_the_delete_guard(vault_settings, db, tmp_path):
    sync(vault_settings)
    before = snapshot(db)
    empty = tmp_path / "empty"
    empty.mkdir()
    s = vault_settings.model_copy(update={"vault": vault_settings.vault.model_copy(update={"path": empty})})
    assert sync(s, dry_run=True).load is None
    assert "would stop" in "\n".join(sync(s, dry_run=True).report.neo4j)
    with pytest.raises(runner.DeleteGuardStop):
        sync(s)
    assert snapshot(db) == before
    r = sync(s, allow_deletes=True)
    assert r.load.deleted == len(before[0])
    assert snapshot(db) == ({}, set())


def test_dry_run_writes_nothing(vault_settings, db):
    r = sync(vault_settings, dry_run=True)
    assert r.load is None and r.report.status["new"] > 0
    assert snapshot(db) == ({}, set())


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_edits_give_the_same_graph_as_a_fresh_load(vault_settings, db, seed):
    rng = random.Random(seed)
    vault = vault_settings.vault.path
    sync(vault_settings)
    made = removed_edges = 0

    def notes() -> list[Path]:
        return sorted(p for folder in ("Evergreen", "Literature", "Reference", "Artifact") for p in (vault / folder).glob("*.md")
                      if not p.name.endswith(".excalidraw.md") and not p.name.startswith("Template"))

    def titles() -> list[str]:
        return [p.stem for p in notes()]

    for _ in range(20):
        op = rng.choice(["touch", "add_link", "drop_link", "drop_line", "new", "delete", "rename", "retag"])
        target = rng.choice(notes())
        if op == "touch":
            touch(target)
        elif op == "add_link":
            other = rng.choice(titles() + ["Not written yet"])
            rel = rng.choice(["", "(belong-to:: ", "(similar-to:: "])
            write(target, target.read_text(encoding="utf-8") + f"\n# Notes\n- {rel}[[{other}]]{')' if rel else ''}\n")
        elif op == "drop_link":
            # Prefer links to existing notes: those are the ones with edges to remove.
            text = target.read_text(encoding="utf-8")
            existing = {x.lower() for x in titles()}
            found = re.findall(r"!?\[\[([^\]|#^]+)[^\]]*\]\]", text)
            links = [m for m in re.finditer(r"!?\[\[([^\]|#^]+)[^\]]*\]\]", text) if m.group(1).strip().lower() in existing]
            if links or found:
                m = rng.choice(links) if links else next(re.finditer(r"!?\[\[[^\]]+\]\]", text))
                write(target, text[: m.start()] + text[m.end():])
        elif op == "drop_line":
            lines = target.read_text(encoding="utf-8").splitlines()
            if lines:
                del lines[rng.randrange(len(lines))]
            write(target, "\n".join(lines) + "\n")
        elif op == "new":
            made += 1
            other = rng.choice(titles())
            write(vault / "Evergreen" / f"Random note {seed}-{made}.md",
                  f"---\ntags: [evergreen/concept]\n---\n# Notes\n- links to [[{other}]] and [[Not written yet]]\n")
        elif op == "delete" and len(notes()) > 15:
            target.unlink()
        elif op == "rename":
            made += 1
            new = target.with_name(f"Renamed {seed}-{made}.md")
            target.rename(new)
            touch(new)
        elif op == "retag":
            write(target, target.read_text(encoding="utf-8").replace("literature/", "evergreen/", 1))
        before = snapshot(db)[1]
        sync(vault_settings, allow_deletes=True)
        removed_edges += len(before - snapshot(db)[1])

    assert removed_edges > 0  # the run did take edges away, not only add them
    incremental = snapshot(db)
    db.execute_query("MATCH (n) DETACH DELETE n")
    sync(vault_settings)
    assert snapshot(db) == incremental
