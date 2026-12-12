"""The compass: a note's relations placed around it by `relations.compass`.

North the more general ideas, south the more specific ones and what follows, west
the alike, east the contrasts; beside them the plain links, the edges the compass
doesn't place, and the unresolved targets. The placement is pure, so it can be
tested without Neo4j.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from vaultgraph.config import SIDES, CompassConfig, Settings, Side
from vaultgraph.features.common import EdgeNote, Rows, edge_note
from vaultgraph.features.note import note_row
from vaultgraph.graph.client import GraphClient
from vaultgraph.models.domain import LINKS_TO
from vaultgraph.text import plain, relation_name, relation_type


class CompassRow(BaseModel):
    relation: str  # as the vault writes it: belong-to
    # out: written in this note; in: written in the other note; both: a relation whose
    # name and inverse are the same (similar-to), whichever note wrote it
    direction: Literal["out", "in", "both"]
    label: str  # the relation's name (out, both) or inverse (in)
    notes: list[EdgeNote]


class CompassSide(BaseModel):
    side: Side
    name: str  # what the side means: "More general"
    rows: list[CompassRow]
    questions: list[str] = []  # the questions of the side's relations, only when it has no rows


class Compass(BaseModel):
    """A note's relations placed around it: north the more general ideas, south the more
    specific ones and what follows, west the alike, east the contrasts."""

    path: str
    title: str
    label: str | None = None
    subtype: str | None = None
    north: CompassSide
    south: CompassSide
    west: CompassSide
    east: CompassSide
    links_out: list[EdgeNote] = []  # plain links with no other edge between the two notes
    links_in: list[EdgeNote] = []
    other: list[CompassRow] = []  # frontmatter edges, and typed ones the compass doesn't place
    unresolved: list[str] = []  # links to notes that don't exist


OPPOSITE: dict[str, str] = {"north": "south", "south": "north", "west": "west", "east": "east"}


def by_title(notes: list[EdgeNote]) -> list[EdgeNote]:
    return sorted(notes, key=lambda n: (plain(n.title), n.path))


def build_compass(head: dict[str, Any], out_rows: Rows, in_rows: Rows, unresolved: list[str],
                  cfg: CompassConfig | None) -> Compass:
    """Place a note's edges around it.

    `head` is the note's `path`, `title`, `label`, `subtype`; `out_rows` and `in_rows` its
    edges as `{type, path, title, label, subtype, count}`. A relation written in this note
    goes to its side under its name; written in the other note, under its inverse, on the
    opposite side for north and south. A relation whose name and inverse are the same
    is one row, each note once. A plain link is listed only when no other edge joins the
    two notes. A note's links to itself are left out.
    """
    me = head["path"]
    out_rows = [r for r in out_rows if r["path"] != me]
    in_rows = [r for r in in_rows if r["path"] != me]
    relations = cfg.relations if cfg else {}
    placed = {relation_type(k): k for k in relations}

    def notes_of(rows: Rows, edge_type: str) -> list[EdgeNote]:
        return [edge_note(r) for r in rows if r["type"] == edge_type]

    named: dict[str, list[CompassRow]] = {s: [] for s in SIDES}
    inverse: dict[str, list[CompassRow]] = {s: [] for s in SIDES}
    for key, rel in relations.items():
        t = relation_type(key)
        out, inn = notes_of(out_rows, t), notes_of(in_rows, t)
        if rel.name == rel.inverse and OPPOSITE[rel.side] == rel.side:
            seen = {n.path: n for n in [*out, *inn]}
            if seen:
                named[rel.side].append(CompassRow(relation=key, direction="both", label=rel.name, notes=by_title(list(seen.values()))))
            continue
        if out:
            named[rel.side].append(CompassRow(relation=key, direction="out", label=rel.name, notes=by_title(out)))
        if inn:
            inverse[OPPOSITE[rel.side]].append(CompassRow(relation=key, direction="in", label=rel.inverse, notes=by_title(inn)))

    def side(s: str) -> CompassSide:
        rows = named[s] + inverse[s]
        questions = [] if rows else [r.question for r in relations.values() if r.side == s]
        return CompassSide(side=s, name=cfg.sides[s] if cfg else s, rows=rows, questions=questions)  # type: ignore[arg-type]

    other: list[CompassRow] = []
    for direction, rows in (("out", out_rows), ("in", in_rows)):
        for t in sorted({r["type"] for r in rows} - set(placed) - {LINKS_TO}):
            other.append(CompassRow(relation=relation_name(t), direction=direction, label=relation_name(t),  # type: ignore[arg-type]
                                    notes=by_title(notes_of(rows, t))))

    joined = {r["path"] for r in [*out_rows, *in_rows] if r["type"] != LINKS_TO}
    return Compass(
        path=me, title=head["title"], label=head.get("label"), subtype=head.get("subtype"),
        north=side("north"), south=side("south"), west=side("west"), east=side("east"),
        links_out=by_title([n for n in notes_of(out_rows, LINKS_TO) if n.path not in joined]),
        links_in=by_title([n for n in notes_of(in_rows, LINKS_TO) if n.path not in joined]),
        other=other,
        unresolved=sorted(unresolved, key=plain),
    )


def compass(client: GraphClient, settings: Settings, path: str) -> Compass | None:
    """The note's relations around it, placed by `relations.compass`."""
    row = note_row(client, path)
    if row is None:
        return None
    props = row["props"]
    head = {"path": props["path"], "title": props["title"], "label": row["label"], "subtype": props.get("subtype")}
    return build_compass(head, row["out_edges"], row["in_edges"], props.get("unresolved_targets") or [],
                         settings.relations.compass)
