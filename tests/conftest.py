from __future__ import annotations

from pathlib import Path

import pytest

from vaultgraph.config import DEFAULT_CONFIG, Settings, load_settings
from vaultgraph.ingestion.parse import parse_file
from vaultgraph.ingestion.resolver import TitleIndex, resolve_record
from vaultgraph.ingestion.scanner import scan

TESTS = Path(__file__).parent
FIXTURE_VAULT = TESTS / "fixtures" / "vault"
EXPECTED = TESTS / "expected"


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("VAULTGRAPH_VAULT_PATH", str(FIXTURE_VAULT))
        s = load_settings(DEFAULT_CONFIG)
    return s.model_copy(
        update={
            "vault": s.vault.model_copy(update={"path": FIXTURE_VAULT}),
            "output_dir": tmp_path_factory.mktemp("output"),
        }
    )


@pytest.fixture(scope="session")
def files(settings):
    return scan(settings.vault.path, settings.vault.include_folders, settings.vault.exclude)


@pytest.fixture(scope="session")
def index(files) -> TitleIndex:
    return TitleIndex.build(files)


@pytest.fixture(scope="session")
def records(settings, files, index):
    """Every fixture note, parsed and resolved, by path."""
    out = {}
    for f in files:
        if f.is_note:
            rec = parse_file(f, settings)
            resolve_record(rec, index)
            out[f.path] = rec
    return out
