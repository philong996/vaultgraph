"""Domain graph records (see docs/graph-design.md, Domain graph): one node class
per note entity on a shared `:Note` base, the links written in notes, the
parser output that carries them, and the sync records that track `:Note`
state between runs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, Field

from vaultgraph.models.lexical import Section

NoteLabel = Literal["Evergreen", "Literature", "Reference", "Artifact"]
Status = Literal["new", "modified", "unchanged", "removed"]
Resolution = Literal["note", "unresolved", "self", "dropped_excluded", "dropped_non_note"]

# The edge type of a plain wikilink; typed relations and frontmatter edges are named from config.
LINKS_TO = "LINKS_TO"


# --- Links written in a note -------------------------------------------------


class Resolved(BaseModel):
    """Filled in by `ingestion.resolver`; empty straight out of the parser."""

    resolution: Resolution | None = None
    resolved_path: str | None = None


class Link(Resolved):
    """A wikilink or embed in a kept section."""

    target: str  # text before |, #, ^ ("" for a same-note link like [[#^id]])
    subpath: str | None = None
    display: str | None = None
    is_embed: bool = False
    section: str  # heading path, e.g. "Summary > Overview"


class TypedRelation(Resolved):
    """`(key:: [[X]])` with a key from the relation vocabulary."""

    key: str  # vault key, e.g. "belong-to"
    type: str  # relationship type, e.g. "BELONG_TO"
    target: str
    display: str | None = None
    evidence: str  # the source line, cleaned
    section: str


class FrontmatterLink(Resolved):
    """A wikilink in a frontmatter field that the note's entity turns into an edge."""

    field: str  # "author", "people"
    rel: str  # relationship type the field produces (relations.frontmatter_edges)
    target: str
    display: str | None = None


# --- Note nodes --------------------------------------------------------------
# Every note node has two labels: its entity label and `:Note`. `NoteBase`
# holds the shared `:Note` properties; each entity class adds its own.


class NoteBase(BaseModel):
    """Shared `:Note` properties (docs/graph-design.md, Shared properties)."""

    path: str  # vault-relative, NFC, "/" separated
    title: str
    title_key: str
    aliases: list[str] = []
    subtype: str | None = None  # first tag segment after the entity, e.g. "concept"
    tags: list[str] = []
    is_empty: bool
    word_count: int
    body_hash: str
    mtime: datetime | None = None
    unresolved_targets: list[str] = []  # filled by the resolver


class EvergreenNote(NoteBase):
    """`:Evergreen:Note`. No entity-specific frontmatter yet."""

    label: Literal["Evergreen"] = "Evergreen"


class LiteratureNote(NoteBase):
    """`:Literature:Note`."""

    label: Literal["Literature"] = "Literature"
    source_title: str | None = None  # frontmatter `title`
    source_url: str | None = None  # frontmatter `source`
    published_year: int | None = None
    status: str | None = None  # e.g. "captured", "archived"


class ReferenceNote(NoteBase):
    """`:Reference:Note`. The properties below apply to `event` notes, then to `people` notes."""

    label: Literal["Reference"] = "Reference"
    date: str | None = None  # ISO, may be partial, e.g. "2019-06"
    change_type: str | None = None  # gain, loss, crisis, milestone, discovery
    scale: str | None = None  # major, moderate, minor
    years: list[int] = []
    occupation: list[str] = []  # as written, e.g. ["philosopher", "writer"]
    year_of_birth: int | None = None  # negative for BCE
    year_of_death: int | None = None


class ArtifactNote(NoteBase):
    """`:Artifact:Note`. The properties below apply to `project` notes."""

    label: Literal["Artifact"] = "Artifact"
    active: bool | None = None
    years: list[int] = []


Note = Annotated[
    Union[EvergreenNote, LiteratureNote, ReferenceNote, ArtifactNote],
    Field(discriminator="label"),
]

NOTE_CLASSES: dict[NoteLabel, type[NoteBase]] = {
    "Evergreen": EvergreenNote,
    "Literature": LiteratureNote,
    "Reference": ReferenceNote,
    "Artifact": ArtifactNote,
}


# --- Parser output -----------------------------------------------------------


class ParsedNote(BaseModel):
    """One parsed note: the node to write (`node`), plus what the loader turns
    into edges and chunks, plus what the graph health report counts. Only `node`
    becomes node properties."""

    node: Note
    subtype_path: str | None = None  # full tag remainder, e.g. "concept/analogy"
    frontmatter: dict[str, Any] = {}
    sections: list[Section] = []
    links: list[Link] = []
    typed_relations: list[TypedRelation] = []
    frontmatter_links: list[FrontmatterLink] = []
    unknown_fields: list[str] = []  # inline (key:: [[X]]) keys outside the vocabulary
    unknown_frontmatter: list[str] = []  # frontmatter keys not read for this entity/subtype
    parse_errors: list[str] = []

    @property
    def path(self) -> str:
        return self.node.path


# --- Sync records ------------------------------------------------------------


class NoteEntry(BaseModel):
    """One line of notes.jsonl.

    `note` is present for every parsed note. Notes skipped because their mtime
    did not change, and removed notes, carry only path/mtime/body_hash.
    """

    status: Status
    rebuild: bool = False  # outgoing edges must be rebuilt by the loader
    path: str
    mtime: datetime | None = None
    body_hash: str | None = None
    note: ParsedNote | None = None

    def to_json_line(self) -> str:
        return self.model_dump_json(exclude_none=True)


class StoredNote(BaseModel):
    """What sync needs to know about a `:Note` already in Neo4j."""

    path: str
    mtime: datetime | None = None
    body_hash: str | None = None
    title_key: str | None = None
    unresolved_targets: list[str] = Field(default_factory=list)
    links_to: list[str] = Field(default_factory=list)  # target paths of every outgoing note-to-note edge
