"""Compare every fixture ParsedNote with tests/expected/.

Regenerate after an intended parser change, then review the diff:
    UPDATE_GOLDEN=1 uv run pytest tests/unit/test_golden.py
"""

import json
import os

import pytest

from tests.conftest import EXPECTED, FIXTURE_VAULT


def expected_path(note_path: str):
    return EXPECTED / (note_path[:-3] + ".json")


def snapshot(rec) -> dict:
    return rec.model_dump(mode="json", exclude={"node": {"mtime"}})


def note_paths():
    return sorted(
        p.relative_to(FIXTURE_VAULT).as_posix()
        for p in FIXTURE_VAULT.rglob("*.md")
        if p.relative_to(FIXTURE_VAULT).parts[0] in {"Evergreen", "Literature", "Reference", "Artifact"}
    )


@pytest.mark.parametrize("path", note_paths())
def test_golden(records, path):
    import unicodedata

    path = unicodedata.normalize("NFC", path)
    if path not in records:
        pytest.skip("excluded note")
    got = snapshot(records[path])
    target = expected_path(path)
    if os.environ.get("UPDATE_GOLDEN"):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    assert target.exists(), f"no golden file; run with UPDATE_GOLDEN=1 ({target})"
    assert json.loads(target.read_text(encoding="utf-8")) == got
