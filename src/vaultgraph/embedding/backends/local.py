"""The `local` backend: a sentence-transformers model folder, loaded offline.

torch and sentence-transformers are imported on the first `embed` call, so
building the backend (for `--dry-run`, the model check, or `--help`) stays fast.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from vaultgraph.config import LocalBackendConfig
from vaultgraph.embedding.embedder import BackendUnavailable

# Longest input the model is given. The chunker keeps chunks far below it; a
# longer input is a chunker bug, which `embed` reports before calling the model.
MAX_SEQ_LENGTH = 1024

WEIGHT_FILES = ["model.safetensors", "pytorch_model.bin"]
WEIGHT_INDEXES = ["model.safetensors.index.json", "pytorch_model.bin.index.json"]
TOKENIZER_FILES = ["tokenizer.json", "tokenizer_config.json"]
# Modules that keep no files of their own, e.g. sentence_transformers.models.Normalize.
NO_FILE_MODULES = {"Normalize"}


def missing_files(folder: Path) -> list[str]:
    """What the sentence-transformers folder lacks, read from its own `modules.json`,
    so any model layout works: single or sharded weights, safetensors or .bin, any
    pooling and extra modules. Empty when nothing is missing. Loading can still
    fail on a damaged file; `LocalBackend.load` reports that too."""
    if not folder.is_dir():
        return [f"the folder {folder}"]
    modules_file = folder / "modules.json"
    if not modules_file.is_file():
        # Without it, sentence-transformers would guess mean pooling, wrong for most models.
        return ["modules.json"]
    try:
        modules = json.loads(modules_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ["modules.json (unreadable)"]

    missing: list[str] = []
    for m in modules:
        kind = str(m.get("type", "")).rsplit(".", 1)[-1]
        sub = folder / m.get("path", "")
        prefix = f"{m['path']}/" if m.get("path") else ""
        if kind == "Transformer":
            if not (sub / "config.json").is_file():
                missing.append(f"{prefix}config.json")
            if not any((sub / f).is_file() for f in TOKENIZER_FILES):
                missing.append(f"{prefix}tokenizer ({' or '.join(TOKENIZER_FILES)})")
            missing += [prefix + w for w in _missing_weights(sub)]
        elif kind not in NO_FILE_MODULES and not (sub / "config.json").is_file():
            missing.append(f"{prefix}config.json")
    return missing


def _missing_weights(folder: Path) -> list[str]:
    if any((folder / f).is_file() for f in WEIGHT_FILES):
        return []
    for index in WEIGHT_INDEXES:
        if (folder / index).is_file():
            try:
                shards = set(json.loads((folder / index).read_text(encoding="utf-8"))["weight_map"].values())
            except (OSError, ValueError, KeyError):
                return [f"{index} (unreadable)"]
            return sorted(s for s in shards if not (folder / s).is_file())
    return [f"weights ({', '.join(WEIGHT_FILES + WEIGHT_INDEXES)})"]


def _thread_lock_for_tqdm() -> None:
    """Give tqdm a plain thread lock before encode() first runs.

    sentence-transformers wraps every encode() in tqdm's trange, even with the
    progress bar off, and tqdm's default lock includes a multiprocessing
    semaphore. Embedding runs in one process, so that semaphore is never needed;
    and when a long-running process such as `vaultgraph serve` is stopped with
    SIGTERM, the exit cleanup that would remove it doesn't run, and the resource
    tracker warns about "leaked semaphore objects" (named /loky-..., since
    joblib sets the name prefix).
    """
    from tqdm import tqdm

    tqdm.set_lock(threading.RLock())


class LocalBackend:
    def __init__(self, cfg: LocalBackendConfig, batch_size: int = 16):
        self.cfg = cfg
        self.batch_size = batch_size
        self.model_id = f"local:{cfg.model}"
        self.max_input_tokens = MAX_SEQ_LENGTH
        self._model: Any = None
        self.device: str | None = None  # known once loaded

    @property
    def details(self) -> dict[str, str]:
        return {"path": str(self.cfg.path), "device": self.device or self.cfg.device, "dtype": self.cfg.dtype}

    def load(self) -> None:
        if self._model is not None:
            return
        missing = missing_files(self.cfg.path)
        if missing:
            raise BackendUnavailable(
                f"model folder {self.cfg.path} is incomplete, missing: {', '.join(missing)}. "
                "See README.md, Model files."
            )
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        try:
            import torch
            from sentence_transformers import SentenceTransformer
            from transformers.utils import logging as hf_logging
        except ImportError as e:
            raise BackendUnavailable(f"{e.name} is not installed: run `uv sync --extra embed`") from e

        hf_logging.disable_progress_bar()
        _thread_lock_for_tqdm()
        device = self.cfg.device
        if device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        try:
            self._model = SentenceTransformer(
                str(self.cfg.path),
                device=device,
                local_files_only=True,
                model_kwargs={"dtype": getattr(torch, self.cfg.dtype)},
            )
        except (OSError, ValueError) as e:  # a damaged or unsupported file the check can't see
            raise BackendUnavailable(f"can't load the model in {self.cfg.path}: {e}") from e
        self._model.max_seq_length = MAX_SEQ_LENGTH
        self.device = device

    def close(self) -> None:
        """Drop the model and give its memory back. Dropping the reference isn't enough on
        a GPU: torch keeps the freed blocks in its cache, so the cache is emptied too."""
        if self._model is None:
            return
        self._model = None
        import gc

        import torch

        gc.collect()
        if self.device == "mps":
            torch.mps.empty_cache()
        elif self.device and self.device.startswith("cuda"):
            torch.cuda.empty_cache()

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.load()
        vectors = self._model.encode(
            texts,
            batch_size=self.batch_size,
            prompt="",  # the instruction is added by Embedder, never the model's built-in prompts
            normalize_embeddings=False,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.tolist()
