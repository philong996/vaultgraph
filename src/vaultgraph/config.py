"""Typed settings from config.yaml (structure) and .env (secrets, vault path)."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from vaultgraph.models.domain import NoteLabel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config.yaml"


class VaultPathNotSet(ValueError):
    """No vault path in --vault, the environment, .env, or the config file."""


class VaultConfig(BaseModel):
    path: Path
    include_folders: list[str] = ["Evergreen", "Literature", "Reference", "Artifact"]
    exclude: list[str] = []

    @field_validator("path", mode="before")
    @classmethod
    def _expand(cls, v: str | Path) -> Path:
        return Path(os.path.expanduser(str(v)))


class ParserConfig(BaseModel):
    keep_sections: list[str] = ["Notes", "Note", "Summary", "Content", "Context", "Learnings"]
    keep_preamble: bool = True
    strip_fence_languages: list[str] = ["datacorejsx", "datacore", "dataview", "dataviewjs"]


# Relationship type written by the parser itself for every body link.
BUILT_IN_TYPES = {"LINKS_TO"}
_TYPE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


class FrontmatterEdge(BaseModel):
    """A frontmatter field whose wikilinks become edges, e.g. `author` on Literature."""

    entity: NoteLabel
    field: str
    type: str  # relationship type, e.g. "AUTHORED_BY"
    subtypes: list[str] = []  # read only on these subtypes; empty: every subtype

    @field_validator("type")
    @classmethod
    def _check_type(cls, v: str) -> str:
        if not _TYPE_RE.match(v):
            raise ValueError(f"relationship type must be UPPER_SNAKE_CASE: {v!r}")
        return v


Side = Literal["north", "south", "west", "east"]
SIDES: tuple[str, ...] = get_args(Side)


class CompassRelation(BaseModel):
    """Where a relation sits around a note, and what it is called from each end."""

    side: Side
    name: str  # written in this note: "Belongs to"
    inverse: str  # written in the other note: "Members"
    hint: str  # keywords for the notes it would link, shown on an empty side


class CompassConfig(BaseModel):
    sides: dict[Side, str] = {}  # what each side means: north -> "More general"
    relations: dict[str, CompassRelation] = {}  # vault key -> placement, in the order rows show

    @model_validator(mode="after")
    def _check_sides(self) -> CompassConfig:
        missing = [s for s in SIDES if not (self.sides.get(s) or "").strip()]
        if missing:
            raise ValueError(f"compass.sides needs a name for {', '.join(missing)}")
        return self


class RelationsConfig(BaseModel):
    vocabulary: list[str] = []
    symmetric: list[str] = []
    compass: CompassConfig | None = None
    hierarchy: list[str] = []  # the relations that build the Hierarchy's trees, child -> parent
    frontmatter_edges: list[FrontmatterEdge] = []

    @model_validator(mode="after")
    def _check_compass(self) -> RelationsConfig:
        if self.compass is None:
            return self
        vocab = [v.strip() for v in self.vocabulary]
        missing = [v for v in vocab if v not in self.compass.relations]
        if missing:
            raise ValueError(f"compass.relations has no entry for {', '.join(missing)}")
        extra = [k for k in self.compass.relations if k not in vocab]
        if extra:
            raise ValueError(f"compass.relations lists {', '.join(extra)}, which is not in the vocabulary")
        return self

    @model_validator(mode="after")
    def _check_hierarchy(self) -> RelationsConfig:
        vocab = {v.strip() for v in self.vocabulary}
        extra = [h for h in self.hierarchy if h not in vocab]
        if extra:
            raise ValueError(f"relations.hierarchy lists {', '.join(extra)}, which is not in the vocabulary")
        return self

    @model_validator(mode="after")
    def _check_frontmatter_edges(self) -> RelationsConfig:
        taken = BUILT_IN_TYPES | {v.strip().upper().replace("-", "_") for v in self.vocabulary}
        seen: set[tuple[str, str]] = set()
        for e in self.frontmatter_edges:
            if e.type in taken:
                raise ValueError(f"frontmatter edge type {e.type} is already a built-in or vocabulary type")
            if (e.entity, e.field) in seen:
                raise ValueError(f"frontmatter field {e.entity}.{e.field} is listed twice")
            seen.add((e.entity, e.field))
        return self


def _anchor(v: Path) -> Path:
    """A relative path in config.yaml is relative to the repo root, so the CLI works from any folder."""
    v = Path(os.path.expanduser(str(v)))
    return v if v.is_absolute() else PROJECT_ROOT / v


DEFAULT_MODEL_DIR = Path("resources/embedding_models/qwen3-embedding-0.6b")


NOTE_LABELS: tuple[str, ...] = get_args(NoteLabel)


class ChunkingConfig(BaseModel):
    # Tokenizer used to measure chunk sizes, independent of the embedding backend.
    tokenizer: Path = DEFAULT_MODEL_DIR
    max_chunk_tokens: int = Field(800, gt=0)
    # Sections cut into one chunk per block (top-level bullet or paragraph), as <Entity>.<Section>.
    split_by_block: list[str] = []

    @field_validator("split_by_block")
    @classmethod
    def _check_split_by_block(cls, v: list[str]) -> list[str]:
        for item in v:
            entity, dot, section = item.partition(".")
            if not dot or not section.strip() or entity not in NOTE_LABELS:
                raise ValueError(
                    f"split_by_block entries are <Entity>.<Section> with an entity of {', '.join(NOTE_LABELS)}: {item!r}"
                )
        return v

    @property
    def block_sections(self) -> frozenset[tuple[str, str]]:
        return frozenset(tuple(item.split(".", 1)) for item in self.split_by_block)  # type: ignore[misc]

    @field_validator("tokenizer", mode="after")
    @classmethod
    def _anchor_tokenizer(cls, v: Path) -> Path:
        return _anchor(v)


class LocalBackendConfig(BaseModel):
    """The `local` backend: a sentence-transformers model folder."""

    path: Path = DEFAULT_MODEL_DIR
    model: str = "Qwen3-Embedding-0.6B"  # name in the model id stored on chunks
    device: Literal["auto", "mps", "cpu"] = "auto"
    dtype: Literal["float32", "float16"] = "float32"

    @field_validator("path", mode="after")
    @classmethod
    def _anchor_path(cls, v: Path) -> Path:
        return _anchor(v)


class EmbeddingConfig(BaseModel):
    # The only backend for now. A later backend adds its name here and its own
    # block below; blocks of other backends are ignored (not validated).
    backend: Literal["local"] = "local"
    dimensions: int = Field(1024, gt=0)
    batch_size: int = Field(16, gt=0)
    query_instruction: str = ""
    # The API and the MCP server drop the model after this long with no search by meaning,
    # freeing its memory; the next search loads it again. 0 keeps it loaded.
    unload_idle_minutes: float = Field(10, ge=0)
    local: LocalBackendConfig = Field(default_factory=LocalBackendConfig)


class MissingLinksConfig(BaseModel):
    neighbours_per_chunk: int = Field(30, gt=0)  # chunks asked of the vector index for each chunk
    min_score: float = Field(0.80, ge=-1, le=1)  # pairs below this aren't listed; scores only rank
    duplicate_score: float = Field(0.97, ge=-1, le=1)  # at or above: marked as a possible duplicate
    similar_limit: int = Field(10, gt=0)  # notes in the note page's Similar notes panel


class BlocksConfig(BaseModel):
    """Blocks: each block chunk of a `from` note matched against the notes of the `to` entities."""

    model_config = {"populate_by_name": True}

    from_: list[NoteLabel] = Field(["Literature"], alias="from")
    to: list[NoteLabel] = ["Evergreen"]
    neighbours: int = Field(50, gt=0)  # chunks asked of the vector index per block
    matches: int = Field(3, gt=0)  # target notes listed per block
    min_tokens: int = Field(15, ge=0)  # shorter blocks (prefix excluded) are listed as short, not matched
    min_score: float = Field(0.85, ge=-1, le=1)  # a block whose best match scores this or more is similar
    min_match_score: float = Field(0.80, ge=-1, le=1)  # unlinked notes scoring less are not listed

    @model_validator(mode="after")
    def _match_floor_below_similar(self) -> BlocksConfig:
        if self.min_match_score > self.min_score:
            raise ValueError("blocks.min_match_score must not exceed blocks.min_score")
        return self


class EvaluationConfig(BaseModel):
    k: list[int] = [5, 10, 20]


class SuggestionsConfig(BaseModel):
    missing_links: MissingLinksConfig = Field(default_factory=MissingLinksConfig)
    evaluation: EvaluationConfig = Field(default_factory=EvaluationConfig)


# The variable-length bound written in queries/relationship/*.cypher; Cypher can't take it as a parameter.
PATH_QUERY_HOPS = 12


class PathsConfig(BaseModel):
    """Relationship explanation: the shortest paths between two notes."""

    max_hops: int = Field(6, gt=0)  # default length of the paths shown
    search_hops: int = PATH_QUERY_HOPS  # how far the distance is looked for
    max_paths: int = Field(5, gt=0)  # shortest paths shown, typed-richest first

    @model_validator(mode="after")
    def _check_hops(self) -> PathsConfig:
        if self.search_hops != PATH_QUERY_HOPS:
            raise ValueError(
                f"paths.search_hops must be {PATH_QUERY_HOPS}, the bound written in queries/relationship/*.cypher; "
                "change both together"
            )
        if self.max_hops > self.search_hops:
            raise ValueError(f"paths.max_hops ({self.max_hops}) can't exceed paths.search_hops ({self.search_hops})")
        return self


DEFAULT_SPLIT_ABOVE = 30  # notes; topics.layers
DEFAULT_NAME_SHARE = 0.3  # topics.name_share


class TopicLayer(BaseModel):
    """One layer of topics: the first groups the whole graph, a later one splits the topics above it."""

    gamma: float = Field(gt=0)  # higher gives more, smaller topics
    split_above: int | None = None  # only topics with more notes are split; not for the first layer


class TopicsConfig(BaseModel):
    """Topic clusters: Leiden over the links between notes."""

    layers: list[TopicLayer] = Field(
        default_factory=lambda: [TopicLayer(gamma=1.0), TopicLayer(gamma=0.5)], min_length=1
    )
    typed_weight: float = Field(3.0, ge=1)  # a pair with a typed relation, against 1 for any other linked pair
    min_size: int = Field(5, ge=2)  # smaller groups are counted but not listed as topics
    # Of a topic's notes, how many must be below its broadest note for that note to name it
    name_share: float = Field(DEFAULT_NAME_SHARE, gt=0, le=1)
    seed: int = Field(1, ge=0)

    @model_validator(mode="after")
    def _layers_can_split(self) -> TopicsConfig:
        if self.layers[0].split_above is not None:
            raise ValueError("topics.layers: the first layer groups the whole graph, so it takes no split_above")
        for layer in self.layers[1:]:
            if layer.split_above is None:
                layer.split_above = DEFAULT_SPLIT_ABOVE
            if layer.split_above < 2 * self.min_size:
                raise ValueError(
                    f"topics.layers: split_above ({layer.split_above}) must be at least twice min_size ({self.min_size})"
                )
        return self


class BridgeNotesConfig(BaseModel):
    """Bridge notes: the kind of each note, from where its Paths and Spread fall among all of them."""

    # A value is high at or above this percentile of the bridge notes' values, for both metrics.
    high_percentile: int = Field(75, ge=1, le=99)


class ApiConfig(BaseModel):
    """`vaultgraph serve`. The host is always 127.0.0.1 (local only: see docs/architecture.md, Principles)."""

    port: int = Field(8765, gt=0, lt=65536)
    # Origins the browser may call the API from: the web app's own server.
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]


class McpConfig(BaseModel):
    """`vaultgraph mcp`: the read-only MCP server for chat applications."""

    port: int = Field(8766, gt=0, lt=65536)  # `make serve-mcp`: http://127.0.0.1:<port>/mcp

    default_limit: int = Field(20, gt=0)  # rows a list tool returns when the agent gives no limit
    max_limit: int = Field(100, gt=0)  # the most rows one call may ask for
    excerpt_chars: int = Field(400, gt=0)  # chunk texts are cut to this
    max_paths: int = Field(3, gt=0)  # explain_path: shortest paths shown, typed-richest first
    # HTTP only: chat sessions open at once (one more is refused until one ends), and the
    # minutes a session may sit with nothing in flight and no open stream before it is closed.
    max_sessions: int = Field(10, gt=0)
    session_idle_minutes: float = Field(10, gt=0)

    @model_validator(mode="after")
    def _limits(self) -> McpConfig:
        if self.default_limit > self.max_limit:
            raise ValueError(f"mcp.default_limit ({self.default_limit}) can't exceed mcp.max_limit ({self.max_limit})")
        return self


class Neo4jSettings(BaseSettings):
    """Read from the environment / .env."""

    model_config = SettingsConfigDict(
        env_prefix="NEO4J_", env_file=PROJECT_ROOT / ".env", extra="ignore"
    )

    uri: str = "bolt://localhost:7687"
    user: str = "neo4j"
    password: str = ""
    database: str = "neo4j"


class Settings(BaseModel):
    vault: VaultConfig
    parser: ParserConfig = Field(default_factory=ParserConfig)
    relations: RelationsConfig = Field(default_factory=RelationsConfig)
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
    suggestions: SuggestionsConfig = Field(default_factory=SuggestionsConfig)
    blocks: BlocksConfig = Field(default_factory=BlocksConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    topics: TopicsConfig = Field(default_factory=TopicsConfig)
    bridge_notes: BridgeNotesConfig = Field(default_factory=BridgeNotesConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    mcp: McpConfig = Field(default_factory=McpConfig)
    output_dir: Path = Path("output")
    neo4j: Neo4jSettings = Field(default_factory=Neo4jSettings)

    @field_validator("output_dir", mode="after")
    @classmethod
    def _anchor_output(cls, v: Path) -> Path:
        return v if v.is_absolute() else PROJECT_ROOT / v


def load_settings(config_path: Path | None = None) -> Settings:
    path = config_path or Path(os.environ.get("VAULTGRAPH_CONFIG", DEFAULT_CONFIG))
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # Load .env into the process env so VAULTGRAPH_VAULT_PATH can live there too.
    _load_dotenv(PROJECT_ROOT / ".env")
    override = os.environ.get("VAULTGRAPH_VAULT_PATH")
    if override:
        data.setdefault("vault", {})["path"] = override
    if not (data.get("vault") or {}).get("path"):
        raise VaultPathNotSet("No vault path: set VAULTGRAPH_VAULT_PATH in .env, or pass --vault.")
    return Settings.model_validate(data)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
