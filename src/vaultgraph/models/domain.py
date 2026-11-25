"""Domain graph records (see 02-graph-design.md, Domain graph): one node class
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
FrontmatterRel = Literal["AUTHORED_BY", "INVOLVES"]
NoteRole = Literal["book_parent", "chapter"]
Status = Literal["new", "modified", "unchanged", "removed"]
Resolution = Literal["note", "unresolved", "self", "dropped_excluded", "dropped_non_note"]


# --- Links written in a note -------------------------------------------------


class Resolved(BaseModel):
    """Filled in by `sync.resolver`; empty straight out of the parser."""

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


class Chapter(Resolved):
    """`(has_chapter:: [[X]])` in a book parent note."""

    target: str
    order: int  # 1-based position of the field in the parent note


class FrontmatterLink(Resolved):
    """A wikilink in a frontmatter field that the note's entity turns into an edge."""

    field: str  # "author", "people"
    rel: FrontmatterRel  # relationship type the field produces
    target: str
    display: str | None = None


# --- Note nodes --------------------------------------------------------------
# Every note node has two labels: its entity label and `:Note`. `NoteBase`
# holds the shared `:Note` properties; each entity class adds its own.


class NoteBase(BaseModel):
    """Shared `:Note` properties (02-graph-design.md, Shared properties)."""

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
    role: NoteRole | None = None  # set by has_chapter
    chapter_number: int | None = None  # :HAS_CHAPTER order on the parent


class ReferenceNote(NoteBase):
    """`:Reference:Note`. The properties below apply to `event` notes."""

    label: Literal["Reference"] = "Reference"
    date: str | None = None  # ISO, may be partial, e.g. "2019-06"
    change_type: str | None = None  # gain, loss, crisis, milestone, discovery
    scale: str | None = None  # major, moderate, minor
    years: list[int] = []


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
    into edges and chunks, plus what the stats report counts. Only `node`
    becomes node properties."""

    node: Note
    subtype_path: str | None = None  # full tag remainder, e.g. "concept/analogy"
    frontmatter: dict[str, Any] = {}
    sections: list[Section] = []
    links: list[Link] = []
    typed_relations: list[TypedRelation] = []
    chapters: list[Chapter] = []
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
    links_to: list[str] = Field(default_factory=list)  # target paths of :LINKS_TO
