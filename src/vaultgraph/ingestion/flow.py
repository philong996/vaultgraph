"""`vaultgraph pipeline`: the full flow, sync then embed, in one process.

`sync` and `embed` stay separate commands; this only runs them in order. The
notes sync parsed are handed to embed, so they aren't read and parsed twice.
Embed still picks its notes by `chunked_hash != body_hash` (or chunking settings
that changed), so notes changed by an earlier sync that wasn't followed by an
embed are caught up too.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from vaultgraph.config import Settings
from vaultgraph.ingestion import chunker
from vaultgraph.ingestion import embed as embed_runner
from vaultgraph.embedding.embedder import EmbedError, Embedder
from vaultgraph.ingestion import sync as sync_runner


@dataclass
class FlowResult:
    sync: sync_runner.SyncResult | None = None
    embed: embed_runner.EmbedReport | None = None
    embed_error: str | None = None  # embed failed after the graph was synced
    seconds: dict[str, float] = field(default_factory=dict)
    report_file: Path | None = None

    @property
    def ok(self) -> bool:
        return self.embed_error is None

    def markdown(self) -> str:
        out = ["# Pipeline run", ""]
        if self.sync:
            out.append(f"Vault: `{self.sync.report.vault}`")
            out.append("")
        out += ["| Step | Result | Seconds | Report |", "| --- | --- | ---: | --- |"]
        if self.sync:
            r = self.sync.report
            st = r.status
            result = (f"{st.get('new', 0)} new, {st.get('modified', 0)} modified, "
                      f"{st.get('removed', 0)} removed; {r.rebuilt} rebuilt")
            if self.sync.load:
                result += f"; {self.sync.load.edges} edges written"
            out.append(f"| sync | {result} | {self.seconds.get('sync', 0):.3f} | `{r.report_file}` |")
        if self.embed:
            out.append(f"| embed | {self.embed.summary()} | {self.seconds.get('embed', 0):.3f} | `{self.embed.report_file}` |")
        elif self.embed_error:
            out.append(f"| embed | failed: {self.embed_error.replace('|', '/')} | {self.seconds.get('embed', 0):.3f} | |")
        out += ["", f"Total: {sum(self.seconds.values()):.3f} s"]
        return "\n".join(out) + "\n"

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.markdown(), encoding="utf-8")
        self.report_file = path
        return path


def run(
    settings: Settings,
    make_embedder: Callable[[], tuple[Embedder, chunker.CountTokens]],
    full: bool = False,
    allow_deletes: bool = False,
    progress: embed_runner.Progress | None = None,
) -> FlowResult:
    """Sync, then embed. `make_embedder()` returns (Embedder, count_tokens); it is
    called only after sync succeeded, so a sync never waits on the model setup.

    A sync stopped by the delete guard raises `DeleteGuardStop` and nothing is
    embedded. An embed error is recorded in the result: the graph is synced by then."""
    result = FlowResult()
    start = time.perf_counter()
    result.sync = sync_runner.run(settings, full=full, allow_deletes=allow_deletes)
    result.seconds["sync"] = time.perf_counter() - start

    parsed = {e.path: e.note for e in result.sync.entries if e.note is not None}
    start = time.perf_counter()
    try:
        embedder, count_tokens = make_embedder()
        result.embed = embed_runner.run(settings, embedder, count_tokens, progress=progress, parsed=parsed)
    except EmbedError as e:
        result.embed_error = str(e)
    except ImportError as e:
        result.embed_error = f"{e.name} is not installed: run `uv sync --extra embed`"
    result.seconds["embed"] = time.perf_counter() - start
    result.write(settings.output_dir / "pipeline-run.md")
    return result

