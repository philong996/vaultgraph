"""Records passed between the parser, the resolver, and the loader."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

NoteType = Literal["Evergreen", "Literature", "Reference", "Artifact"]
NoteRole = Literal["moc", "book_parent", "chapter"]
Status = Literal["new", "modified", "unchanged", "removed"]
Resolution = Literal["note", "unresolved", "self", "dropped_excluded", "dropped_non_note"]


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
    field: str  # "author", "people", ...
    target: str
    display: str | None = None


class Section(BaseModel):
    section: str  # top-level heading, e.g. "Summary"; "" for the preamble
    heading_path: str  # e.g. "Summary > Overview"
    level: int  # heading level of this block (0 for the preamble)
    order: int
    text: str  # cleaned


class NoteRecord(BaseModel):
    path: str  # vault-relative, NFC, "/" separated
    title: str
    title_key: str
    aliases: list[str] = []
    type: NoteType
    subtype: str | None = None  # e.g. "concept"
    subtype_path: str | None = None  # full tag remainder, e.g. "concept/analogy"
    tags: list[str] = []
    frontmatter: dict[str, Any] = {}
    sections: list[Section] = []
    links: list[Link] = []
    typed_relations: list[TypedRelation] = []
    chapters: list[Chapter] = []
    frontmatter_links: list[FrontmatterLink] = []
    unknown_fields: list[str] = []  # inline (key:: [[X]]) keys outside the vocabulary
    role: NoteRole | None = None
    is_empty: bool
    word_count: int
    body_hash: str
    mtime: datetime | None = None
    parse_errors: list[str] = []
    unresolved_targets: list[str] = []  # filled by the resolver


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
    note: NoteRecord | None = None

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
