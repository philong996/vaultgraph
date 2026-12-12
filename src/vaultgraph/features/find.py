"""Finding notes by name: `find_notes()` for the go-to-note box, and `resolve_note()`,
which turns what an agent calls a note (a path or a title) into the note.

Both match a title or an alias in any case, with or without accents. The matching is
pure, so it can be tested without Neo4j.
"""

from __future__ import annotations

from vaultgraph.features.common import NoteRef, Rows, ref_of
from vaultgraph.graph.client import GraphClient
from vaultgraph.text import nfc, plain, words

SUGGESTIONS = 5  # closest titles offered when nothing matches


def find_rank(query: str, title: str, aliases: list[str]) -> int | None:
    """How well a title (or an alias) matches the query, lower is better; None when it does not.

    Every word of the query must appear in the same title or alias, in any order,
    with or without accents. 0: it starts with the whole query; 1: every word
    starts a word of it; 2: the words appear inside words.
    """
    q, ws = plain(query), words(query)
    if not ws:
        return None
    best = None
    for name in [title, *aliases]:
        t = plain(name)
        if not all(w in t for w in ws):
            continue
        starts = set(t.split())
        rank = 0 if t.startswith(q) else 1 if all(any(s.startswith(w) for s in starts) for w in ws) else 2
        best = rank if best is None else min(best, rank)
    return best


def rank_found(rows: Rows, query: str, limit: int) -> list[NoteRef]:
    """The `find/notes` rows whose title or an alias holds every word of `query`, best match
    first, then the most linked-to."""
    if not words(query):
        return []
    ranked = []
    for r in rows:
        rank = find_rank(query, r["title"], r["aliases"] or [])
        if rank is not None:
            ranked.append((rank, -r["in_links"], r["title"], r))
    ranked.sort(key=lambda x: x[:3])
    return [ref_of(r) for *_, r in ranked[:limit]]


def find_notes(client: GraphClient, query: str, limit: int = 20) -> list[NoteRef]:
    """Notes whose title or an alias holds every word of `query`, best match first, then
    the most linked-to. About 1200 titles are ranked in Python on each call."""
    if not words(query):
        return []
    return rank_found(client.run_named("find/notes"), query, limit)


class NoteNotFound(LookupError):
    """No note has this path, title, or alias."""

    def __init__(self, ref: str, suggestions: list[NoteRef]):
        self.ref, self.suggestions = ref, suggestions
        near = "; ".join(f"{n.title} ({n.path})" for n in suggestions)
        super().__init__(f"no note is called {ref!r}" + (f". Closest titles: {near}" if near else ""))


class AmbiguousNote(LookupError):
    """Several notes have this title or alias."""

    def __init__(self, ref: str, candidates: list[NoteRef]):
        self.ref, self.candidates = ref, candidates
        listed = "; ".join(n.path for n in candidates)
        super().__init__(f"{len(candidates)} notes are called {ref!r}: {listed}. Give the path of the one you mean")


def clean_ref(ref: str) -> str:
    """A reference as an agent may write it: trimmed, NFC, without [[...]] or a |display text."""
    r = nfc(ref.strip())
    if r.startswith("[[") and r.endswith("]]"):
        r = r[2:-2].split("|", 1)[0].split("#", 1)[0].strip()
    return r


def match_ref(rows: Rows, ref: str) -> NoteRef:
    """The note `ref` names, among the `find/notes` rows: its path (with or without `.md`),
    else its title or an alias in any case and with or without accents."""
    r = clean_ref(ref)
    for row in rows:
        if row["path"] in (r, f"{r}.md"):
            return ref_of(row)
    key = plain(r[:-3] if r.lower().endswith(".md") else r)
    if key:
        found = [row for row in rows if key in {plain(n) for n in [row["title"], *(row["aliases"] or [])]}]
        if len(found) == 1:
            return ref_of(found[0])
        if found:
            raise AmbiguousNote(ref, [ref_of(x) for x in sorted(found, key=lambda x: x["path"])])
    raise NoteNotFound(ref, rank_found(rows, r, SUGGESTIONS))


def resolve_note(client: GraphClient, ref: str) -> NoteRef:
    """The note a path or a title names. Raises AmbiguousNote or NoteNotFound."""
    return match_ref(client.run_named("find/notes"), ref)
