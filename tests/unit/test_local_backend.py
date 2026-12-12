"""The model-folder check of the `local` backend, on hand-built folders (no torch, no model)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vaultgraph.embedding.backends.local import missing_files

ST = "sentence_transformers.models."


def make(folder: Path, files: list[str], modules: list[tuple[str, str]] | None) -> Path:
    for f in files:
        (folder / f).parent.mkdir(parents=True, exist_ok=True)
        (folder / f).write_text("{}")
    if modules is not None:
        (folder / "modules.json").write_text(json.dumps(
            [{"idx": i, "name": str(i), "path": p, "type": ST + t} for i, (t, p) in enumerate(modules)]
        ))
    return folder


QWEN_MODULES = [("Transformer", ""), ("Pooling", "1_Pooling"), ("Normalize", "2_Normalize")]
QWEN_FILES = ["config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors", "1_Pooling/config.json"]


def test_the_qwen_layout_is_complete(tmp_path):
    # Normalize has no folder in the Qwen snapshot, and needs none.
    assert missing_files(make(tmp_path, QWEN_FILES, QWEN_MODULES)) == []


@pytest.mark.parametrize("weights", [["pytorch_model.bin"], ["model.safetensors"]])
def test_single_weight_files_of_either_format(tmp_path, weights):
    files = ["config.json", "tokenizer_config.json", "1_Pooling/config.json", *weights]
    assert missing_files(make(tmp_path, files, QWEN_MODULES)) == []


def test_sharded_weights_need_every_shard_in_the_index(tmp_path):
    files = ["config.json", "tokenizer.json", "1_Pooling/config.json", "model-00001-of-00002.safetensors"]
    folder = make(tmp_path, files, QWEN_MODULES)
    (folder / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {
        "a": "model-00001-of-00002.safetensors", "b": "model-00002-of-00002.safetensors",
    }}))
    assert missing_files(folder) == ["model-00002-of-00002.safetensors"]
    (folder / "model-00002-of-00002.safetensors").write_text("{}")
    assert missing_files(folder) == []


def test_extra_modules_are_checked_from_modules_json(tmp_path):
    modules = [("Transformer", ""), ("Pooling", "1_Pooling"), ("Dense", "2_Dense")]
    folder = make(tmp_path, ["config.json", "tokenizer.json", "model.safetensors", "1_Pooling/config.json"], modules)
    assert missing_files(folder) == ["2_Dense/config.json"]


def test_what_is_missing_is_named(tmp_path):
    folder = make(tmp_path, ["config.json"], QWEN_MODULES)
    assert missing_files(folder) == [
        "tokenizer (tokenizer.json or tokenizer_config.json)",
        "weights (model.safetensors, pytorch_model.bin, model.safetensors.index.json, pytorch_model.bin.index.json)",
        "1_Pooling/config.json",
    ]


def test_a_folder_without_modules_json_is_not_a_sentence_transformers_model(tmp_path):
    assert missing_files(make(tmp_path, QWEN_FILES, None)) == ["modules.json"]


def test_a_missing_folder_or_bare_weights_file(tmp_path):
    assert missing_files(tmp_path / "nope") == [f"the folder {tmp_path / 'nope'}"]
    bare = tmp_path / "qwen3-embedding-0.6b"
    bare.write_text("weights")  # the state before the setup in the spec
    assert missing_files(bare) == [f"the folder {bare}"]
