"""Knowledge features on a small vault built to hit each one (specs/02-stat-report/spec.md)."""

from __future__ import annotations

import pytest
from neo4j.exceptions import ClientError

from vaultgraph.analytics import hubs
from vaultgraph.graph.client import GraphClient
from vaultgraph.reports import graph_health, knowledge
from vaultgraph.sync import runner

pytestmark = pytest.mark.integration

NOTES = {
    # hierarchy and rules
    "Evergreen/Root.md": "concept", "Evergreen/Mid.md": "concept: (belong-to:: [[Root]])",
    "Evergreen/Leaf.md": "concept: (belong-to:: [[Mid]])",
    "Evergreen/Inst.md": "concept: (instance-of:: [[Mid]])",
    "Evergreen/Other.md": "concept",
    "Evergreen/Two parents.md": "concept: (belong-to:: [[Root]]) and (belong-to:: [[Other]])",
    "Evergreen/Cyc A.md": "concept: (belong-to:: [[Cyc B]])", "Evergreen/Cyc B.md": "concept: (belong-to:: [[Cyc A]])",
    "Evergreen/Cause.md": "concept: (lead-to:: [[Effect]])", "Evergreen/Effect.md": "concept: (lead-to:: [[Final]])",
    "Evergreen/Final.md": "concept",
    # orphans, one with content and one empty
    "Evergreen/Lonely.md": "concept: alone with some words here", "Evergreen/Empty lonely.md": "concept:",
    # reading gap
    "Literature/Read.md": "article: notes on [[Root]]", "Literature/Unread.md": "article: notes but no ideas yet",
    "Literature/Not started.md": "article:",
    # questions
    "Evergreen/Open Q.md": "question: see [[Root]] and [[Missing note]]",
    "Evergreen/Answered Q.md": "question: see [[Arg]] and [[Missing note]]",
    "Evergreen/Arg.md": "argument: because",
}


def write_vault(path) -> None:
    for rel, spec in NOTES.items():
        subtype, _, body = spec.partition(":")
        entity = rel.split("/", 1)[0].lower()
        text = f"---\ntags: [{entity}/{subtype}]\n---\n"
        if body.strip():
            text += f"# {'Summary' if entity == 'literature' else 'Notes'}\n- {body.strip()}\n"
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text, encoding="utf-8")


@pytest.fixture
def small(vault_settings, tmp_path):
    vault = tmp_path / "small"
    write_vault(vault)
    s = vault_settings.model_copy(update={"vault": vault_settings.vault.model_copy(update={"path": vault})})
    runner.run(s)
    with GraphClient(s.neo4j) as g:
        yield s, g


def names(rows, key="path"):
    return sorted(r[key].rsplit("/", 1)[-1][:-3] for r in rows)


def test_each_knowledge_query(small):
    s, g = small
    k = knowledge.collect(g, s)
    assert [(r["target"], r["notes"]) for r in k.most_wanted] == [("missing note", 2)]
    assert names([{"path": p} for p in k.most_wanted[0]["sources"]]) == ["Answered Q", "Open Q"]

    assert {n: r["empty"] for n, r in zip(names(k.orphans), sorted(k.orphans, key=lambda r: r["path"].rsplit("/", 1)[-1]))} \
        == {"Empty lonely": True, "Lonely": False, "Not started": True, "Unread": False}
    assert names(k.reading_gap) == ["Not started", "Unread"]
    assert names(k.open_questions) == ["Open Q"]

    h = k.hierarchy
    assert h.cycles == [["Evergreen/Cyc A.md", "Evergreen/Cyc B.md"]]
    assert h.several_parents == {"Evergreen/Two parents.md": ["Evergreen/Other.md", "Evergreen/Root.md"]}
    assert sorted(r.path.rsplit("/", 1)[-1] for r in h.roots) == ["Other.md", "Root.md"]

    got = {rule: [(names([{"path": r["a"]}])[0], r["suggest"]) for r in rows] for rule, rows in k.rules.items()}
    assert got == {
        "instance_belong": [("Inst", "(belong-to:: [[Root]])")],
        "belong_chain": [("Leaf", "(belong-to:: [[Root]])")],
        "lead_chain": [("Cause", "(lead-to:: [[Final]])")],
    }


def test_last_synced_is_the_newest_synced_at(small, db):
    s, g = small
    newest = db.execute_query("MATCH (n:Note) RETURN max(n.synced_at) AS t").records[0]["t"].to_native()
    assert graph_health.collect(g, s).last_synced_at == newest


def test_hubs_rank_and_leave_no_gds_graph(small, db):
    _, g = small
    result = hubs.rank(g)
    assert result.error is None
    assert [r["rank"] for r in result.rows] == list(range(1, len(result.rows) + 1))
    scores = [r["score"] for r in result.rows]
    assert scores == sorted(scores, reverse=True)
    by = {r["path"].rsplit("/", 1)[-1][:-3]: r for r in result.rows}
    assert by["Root"]["in_links"] == 4 and by["Root"]["score"] > by["Lonely"]["score"]
    # Leaf and Inst reach Root through Mid; Cause reaches Final through Effect.
    assert (by["Root"]["reach_2"], by["Root"]["reach_3"]) == (6, 6)
    assert (by["Final"]["in_links"], by["Final"]["reach_2"]) == (1, 2)
    assert by["Cyc A"]["reach_3"] == 1  # a cycle does not count the note itself
    assert len(result.rows) == len(NOTES)
    assert db.execute_query("CALL gds.graph.list() YIELD graphName RETURN count(*) AS c").records[0]["c"] == 0


def test_hubs_leave_out_notes_with_chapters(small, db):
    _, g = small
    db.execute_query("MATCH (a:Note {path: 'Literature/Read.md'}), (b:Note {path: 'Literature/Unread.md'}) "
                     "CREATE (a)-[:HAS_CHAPTER]->(b)")
    assert "Read" not in names(hubs.rank(g).rows)


def test_failed_ranking_still_drops_the_gds_graph(small, db):
    _, g = small
    with pytest.raises(ClientError):
        hubs.rank(g, weight="no_such_property")
    assert db.execute_query("CALL gds.graph.list() YIELD graphName RETURN count(*) AS c").records[0]["c"] == 0


def test_both_reports_render_on_the_small_vault(small, tmp_path):
    s, g = small
    health = graph_health.collect(g, s)
    assert health.failed_checks == {}
    text = graph_health.write(health, tmp_path / "graph-health.md").read_text(encoding="utf-8")
    assert "### PASS: Self-loops" in text and "## Orphans" not in text

    k = knowledge.collect(g, s)
    assert k.last_synced_at == health.last_synced_at
    text = knowledge.write(k, tmp_path / "knowledge.md").read_text(encoding="utf-8")
    assert "- Cycle: Cyc A.md → Cyc B.md → Cyc A.md" in text
    assert "| Inst.md | Mid.md | `(belong-to:: [[Root]])` |" in text
    assert "## Checks" not in text
