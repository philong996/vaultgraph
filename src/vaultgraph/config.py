"""Typed settings from config.yaml (structure) and .env (secrets, vault path)."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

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


class RelationsConfig(BaseModel):
    vocabulary: list[str] = []
    symmetric: list[str] = []
    frontmatter_edges: list[FrontmatterEdge] = []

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


class EmbeddingConfig(BaseModel):
    model: str = "Qwen/Qwen3-Embedding-4B"
    dimensions: int = 2560
    query_instruction: str = ""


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
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)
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
