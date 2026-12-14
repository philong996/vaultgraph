"""Blocks of a Literature note against the Evergreen notes, on a throwaway Neo4j with a FakeBackend."""

from __future__ import annotations

import pytest

from fastapi.testclient import TestClient

from tests.fakes import fake_embedder
from tests.integration.test_embed import DIMS, embed
from tests.integration.test_graph_build import sync, write
from tests.integration.test_mcp import ok
from vaultgraph.api.app import create_app
from vaultgraph.graph.client import GraphClient
from vaultgraph.runtime import Runtime, read_only_client
from vaultgraph.features import reading_gap as bl
from vaultgraph.features.missing_links import NoIndex, NotFound

pytestmark = pytest.mark.integration

SOURCE = "Literature/Garden course.md"
WATERING = ("water the beds early in the morning so roots drink before the heat, soak deeply twice a week, "
            "mulch keeps moisture in the soil and drip lines save water in dry summers")
COMPOST = "compost feeds soil microbes, builds structure and holds water; turn the pile every week"


@pytest.fixture
def garden(vault_settings, db):
    v = vault_settings.vault.path
    write(v / "Evergreen/Watering schedule.md", f"---\ntags: [evergreen/procedure]\n---\n# Notes\n{WATERING}\n")
    write(v / "Evergreen/Compost basics.md", f"---\ntags: [evergreen/concept]\n---\n# Notes\n{COMPOST}\n")
    write(v / SOURCE, (
        "---\ntags: [literature/course]\n---\n# Summary\nA course on gardens.\n# Content\n"
        "- [[Compost basics]] zebra quartz violin\n\t- nested words that say nothing about the note\n"
        "- Tiny [[Ada Tran]] bullet\n"
        f"- {WATERING}\n"
        "## Odd ones\n"
        "Xylophone yonder quibble jargon fjord kayak nymph glyph sphinx crypt lynx rhythm wyvern tryst gypsy.\n\n"
        "- [[Not written yet]] and [[Ada Tran]] with enough other words here to pass the minimum length of tokens\n"
        "- A parent bullet whose own line links nothing at all, only plain words about the weather\n"
        "\t- a sub-bullet that links [[Watering schedule]]\n"
    ))
    sync(vault_settings)
    embed(vault_settings)
    return vault_settings


def blocks_of(settings, path=SOURCE, **cfg):
    s = settings.model_copy(update={"blocks": settings.blocks.model_copy(update=cfg)}) if cfg else settings
    with GraphClient(s.neo4j) as g:
        return bl.note_blocks(g, s, path)


def test_each_block_gets_its_state(garden):
    nb = blocks_of(garden, min_score=0.95)
    assert nb.label == "Literature"
    assert [(b.block, b.heading_path, b.state) for b in nb.blocks] == [
        (0, "Content", "linked"),
        (1, "Content", "short"),
        (2, "Content", "similar"),
        (3, "Content > Odd ones", "new"),
        (4, "Content > Odd ones", "new"),
        (5, "Content > Odd ones", "linked"),
    ]
    assert nb.counts == {"linked": 2, "short": 1, "similar": 1, "new": 2}
    assert sum(nb.counts.values()) == len(nb.blocks)


def test_a_linked_note_is_listed_with_its_score_even_when_not_among_the_nearest(garden):
    linked = blocks_of(garden, neighbours=1).blocks[0]
    first = linked.matches[0]
    assert (first.path, first.linked, first.label) == ("Evergreen/Compost basics.md", True, "Evergreen")
    assert first.score is not None and 0 < first.score <= 1
    assert linked.text.startswith("- [[Compost basics]]") and "nested words" in linked.text


def test_the_linked_score_is_on_the_vector_index_scale(garden):
    """The score of a linked note (computed) equals its score as a nearest note (from the index)."""
    linked = blocks_of(garden).blocks[0]
    as_linked = next(m for m in linked.matches if m.linked)
    with GraphClient(garden.neo4j) as g:
        rows = g.run_named("reading_gap/nearest", paths=[SOURCE], neighbours=50, to=["Evergreen"])
    as_nearest = next(r for r in rows if r["block"] == 0 and r["path"] == as_linked.path)
    assert as_linked.score == pytest.approx(as_nearest["score"], abs=1e-6)


def test_a_similar_block_lists_the_closest_notes_and_a_short_one_none(garden):
    nb = blocks_of(garden, min_score=0.95)
    similar, short = nb.blocks[2], nb.blocks[1]
    assert similar.matches[0].path == "Evergreen/Watering schedule.md" and not similar.matches[0].linked
    assert len(similar.matches) <= garden.blocks.matches
    assert all(m.label == "Evergreen" for m in similar.matches)
    assert short.matches == [] and short.tokens < garden.blocks.min_tokens


def test_a_link_in_a_sub_bullet_links_the_block(garden):
    nested = blocks_of(garden).blocks[5]
    assert nested.state == "linked"
    assert [m.path for m in nested.matches if m.linked] == ["Evergreen/Watering schedule.md"]


def test_unresolved_links_are_listed_and_links_outside_to_do_not_link(garden):
    last = blocks_of(garden).blocks[4]
    assert last.unresolved == ["not written yet"]
    assert last.state != "linked"


def test_to_decides_which_links_count(garden):
    nb = blocks_of(garden, to=["Evergreen", "Reference"])
    last = nb.blocks[4]
    assert last.state == "linked"
    assert [m.path for m in last.matches if m.linked] == ["Reference/Ada Tran.md"]
    # A short block that links a `to` note is linked, not short.
    assert nb.blocks[1].state == "linked"


def test_other_entities_and_unknown_notes(garden):
    other = blocks_of(garden, path="Evergreen/Compost basics.md")
    assert (other.applies, other.blocks) == (False, [])
    assert blocks_of(garden).applies
    with pytest.raises(NotFound):
        blocks_of(garden, path="Literature/Nope.md")


def test_no_index_before_the_first_embed(vault_settings, db):
    db.execute_query("DROP INDEX chunk_embedding IF EXISTS")
    sync(vault_settings)
    with pytest.raises(NoIndex):
        blocks_of(vault_settings)


def test_evaluation_ranks_the_linked_note(garden):
    with GraphClient(garden.neo4j) as g:
        ev = bl.evaluate_blocks(g, garden)
    assert ev.notes >= 1 and ev.blocks >= 5
    assert ev.evaluated >= 1 and [r.k for r in ev.recall] == [1, 3]
    assert ev.short >= 1 and ev.unlinked >= 1
    assert ev.linked_score.count == ev.evaluated


def test_reading_gap_keeps_every_literature_note_with_blocks_and_counts_them(garden):
    with GraphClient(garden.neo4j) as g:
        rows = {r["path"]: r for r in bl.reading_gap(g, garden)}
        nb = bl.note_blocks(g, garden, SOURCE)
    # The course links an Evergreen note, so only its blocks keep it on the list.
    assert rows[SOURCE]["blocks"] == len(nb.blocks) == 6
    assert rows[SOURCE]["linked_blocks"] == nb.counts["linked"] == 2
    # A note without blocks and without an Evergreen link is there with zero blocks.
    no_blocks = [r for r in rows.values() if r["blocks"] == 0]
    assert no_blocks and all(r["linked_blocks"] == 0 for r in no_blocks)


def test_every_literature_note_with_blocks_agrees_with_its_page(garden):
    with GraphClient(garden.neo4j) as g:
        for r in bl.reading_gap(g, garden):
            if r["blocks"]:
                nb = bl.note_blocks(g, garden, r["path"])
                assert (r["blocks"], r["linked_blocks"]) == (len(nb.blocks), nb.counts["linked"]), r["path"]


def test_api_and_mcp_return_the_function_s_result(garden):
    with GraphClient(garden.neo4j) as g:
        want = bl.note_blocks(g, garden, SOURCE).model_dump(mode="json")
    app = create_app(garden, embedder_factory=lambda _: fake_embedder(DIMS))
    with TestClient(app, base_url=f"http://127.0.0.1:{garden.api.port}") as c:
        assert c.get("/api/note/blocks", params={"path": SOURCE}).json() == want
        assert c.get("/api/note/blocks", params={"path": "Literature/Nope.md"}).status_code == 404
        ev = c.get("/api/eval/blocks").json()
        assert ev["evaluated"] >= 1
    rt = Runtime(settings=garden, client=read_only_client(garden), embedder_factory=lambda _: fake_embedder(DIMS))
    try:
        got = ok(rt, "extraction_coverage", note="garden course")
    finally:
        rt.client.close()
    assert got["note"]["path"] == SOURCE
    assert [(b["block"], b["state"]) for b in got["blocks"]] == [(b["block"], b["state"]) for b in want["blocks"]]
    assert got["counts"] == want["counts"]
    # Matches without passages; only the blocks of one state when asked.
    assert all(set(m) == {"path", "label", "score", "linked"} for b in got["blocks"] for m in b["matches"])
    assert [(m["path"], m["linked"]) for b in got["blocks"] for m in b["matches"]] == [
        (m["path"], m["linked"]) for b in want["blocks"] for m in b["matches"]]
    rt = Runtime(settings=garden, client=read_only_client(garden), embedder_factory=lambda _: fake_embedder(DIMS))
    try:
        new = ok(rt, "extraction_coverage", note="garden course", state="new")
    finally:
        rt.client.close()
    assert [b["block"] for b in new["blocks"]] == [b["block"] for b in want["blocks"] if b["state"] == "new"]
    assert new["counts"] == want["counts"]
