"""Count tokens with the tokenizer in `chunking.tokenizer`.

Kept apart from the embedder: a hosted backend has no local tokenizer, and chunk
boundaries must not move when the backend changes. Only `tokenizer.json` is read,
with the `tokenizers` library, so counting never loads the model or torch.
"""

from __future__ import annotations

from pathlib import Path

from vaultgraph.embedding.embedder import BackendUnavailable


class TokenCounter:
    def __init__(self, folder: Path):
        file = folder / "tokenizer.json"
        if not file.is_file():
            raise BackendUnavailable(
                f"tokenizer not found: {file}. Set chunking.tokenizer to a folder with tokenizer.json "
            )
        from tokenizers import Tokenizer  # the `embed` extra

        self.folder = folder
        self._tok = Tokenizer.from_file(str(file))
        self._tok.no_truncation()
        self._tok.no_padding()

    def __call__(self, text: str) -> int:
        # Special tokens included: they count toward what the model receives.
        return len(self._tok.encode(text, add_special_tokens=True).ids)
