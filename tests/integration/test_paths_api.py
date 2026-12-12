"""/api/path on a small vault built to hit each case of the relationship explanation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vaultgraph.api.app import create_app
from vaultgraph.ingestion import sync as runner

pytestmark = pytest.mark.integration

NOTES = {
    # typed all the way: Leaf -> Mid -> Root
    "Evergreen/Root.md": "", "Evergreen/Mid.md": "(belong-to:: [[Root]])", "Evergreen/Leaf.md": "(belong-to:: [[Mid]])",
    # plain links only: P1 -> P2 <- P3
    "Evergreen/P1.md": "see [[P2]]", "Evergreen/P2.md": "", "Evergreen/P3.md": "see [[P2]]",
    # a direct plain link, and a longer typed path: S -> X -> T
    "Evergreen/S.md": "see [[T]] (belong-to:: [[X]])", "Evergreen/X.md": "(belong-to:: [[T]])", "Evergreen/T.md": "",
    # a chain of three steps: F1 -> F2 -> F3 -> F4
    "Evergreen/F1.md": "see [[F2]]", "Evergreen/F2.md": "see [[F3]]", "Evergreen/F3.md": "see [[F4]]",
    "Evergreen/F4.md": "",
    "Evergreen/Alone.md": "no links here",
}


def write_vault(path) -> None:
    for rel, body in NOTES.items():
        text = "---\ntags: [evergreen/concept]\n---\n"
        if body:
            text += f"# Notes\n- {body}\n"
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text, encoding="utf-8")


@pytest.fixture
def api(vault_settings, tmp_path):
    vault = tmp_path / "paths"
    write_vault(vault)
    s = vault_settings.model_copy(update={"vault": vault_settings.vault.model_copy(update={"path": vault})})
    runner.run(s)
    with TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.api.port}") as c:
        yield c


def path(api, a, b, **params):
    r = api.get("/api/path", params={"a": f"Evergreen/{a}.md", "b": f"Evergreen/{b}.md", **params})
    assert r.status_code == 200, r.text
    return r.json()


def chain(p):
    return [n["title"] for n in p["notes"]]


def relations(p):
    return [[(e["relation"], e["forward"]) for e in s["edges"]] for s in p["steps"]]


def test_typed_steps_with_their_lines(api):
    r = path(api, "Leaf", "Root")
    assert (r["distance"], r["hops"], r["search_hops"], r["more_paths"]) == (2, 6, 12, 0)
    (p,) = r["paths"]
    assert chain(p) == ["Leaf", "Mid", "Root"] and p["typed_steps"] == 2
    assert relations(p) == [[("belong-to", True)], [("belong-to", True)]]
    assert p["steps"][0]["edges"][0]["evidence"] == "(belong-to:: [[Mid]])"
    assert r["typed_path"] is None  # already shown
    assert path(api, "Root", "Leaf")["paths"][0]["steps"][0]["edges"][0]["forward"] is False


def test_plain_links_against_their_direction(api):
    r = path(api, "P1", "P3")
    (p,) = r["paths"]
    assert chain(p) == ["P1", "P2", "P3"] and p["typed_steps"] == 0
    assert relations(p) == [[("links-to", True)], [("links-to", False)]]
    assert p["steps"][0]["edges"][0]["sections"] == ["Notes"]
    assert r["typed_path"] is None


def test_a_longer_typed_path_is_shown_beside_the_shortest(api):
    r = path(api, "S", "T")
    assert r["distance"] == 1 and [chain(p) for p in r["paths"]] == [["S", "T"]]
    assert chain(r["typed_path"]) == ["S", "X", "T"]
    assert relations(r["typed_path"]) == [[("belong-to", True)], [("belong-to", True)]]


def test_further_than_asked_gives_the_distance_only(api):
    r = path(api, "F1", "F4", hops=2)
    assert (r["distance"], r["paths"], r["typed_path"]) == (3, [], None)
    assert [chain(p) for p in path(api, "F1", "F4", hops=3)["paths"]] == [["F1", "F2", "F3", "F4"]]


def test_an_orphan_has_no_path(api):
    r = path(api, "Alone", "Root")
    assert (r["distance"], r["paths"], r["a_linked"], r["b_linked"]) == (None, [], False, True)


def test_bad_requests(api):
    assert api.get("/api/path", params={"a": "Evergreen/Root.md", "b": "Evergreen/Nope.md"}).status_code == 404
    assert api.get("/api/path", params={"a": "Evergreen/Root.md", "b": "Evergreen/Root.md"}).status_code == 422
    assert api.get("/api/path", params={"a": "Evergreen/Root.md", "b": "Evergreen/Mid.md", "hops": 13}).status_code == 422
