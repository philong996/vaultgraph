"""graph-health.md and the graph-health command, without Neo4j."""

from datetime import datetime, timezone

import pytest
from typer.testing import CliRunner

from vaultgraph.reports import graph_health


def sample(**kw) -> graph_health.GraphHealth:
    base = {
        "vault": "/v", "last_synced_at": datetime(2026, 11, 26, 8, 20, tzinfo=timezone.utc),
        "totals": {"notes": 5, "empty_notes": 2},
        "by_label": [{"label": "Evergreen", "notes": 4}], "by_subtype": [],
        "edges": [{"type": "LINKS_TO", "edges": 7, "link_count": 9}],
        "unresolved_distinct": 1, "checks": {c: [] for c in graph_health.CHECKS},
        "duplicate_titles": [
            {"title_key": "fermentation", "paths": ["Evergreen/Fermentation.md", "Literature/Fermentation.md"]}
        ],
    }
    base.update(kw)
    return graph_health.GraphHealth(**base)


def test_sections_are_in_order():
    text = graph_health.render(sample(), now=datetime(2026, 11, 26, 9, 0, tzinfo=timezone.utc))
    assert text.startswith("# Graph health\n")
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    assert headings == ["## Summary", "## Notes by label", "## Notes by label and subtype", "## Edges by type",
                        "## Checks", "## Duplicate titles (1)"]
    assert "- Last sync: 2026-11-26 08:20 UTC" in text
    assert "- Checks: 4 of 4 passed" in text
    assert "### PASS: Self-loops" in text


def test_duplicate_titles_keep_full_paths():
    assert "Evergreen/Fermentation.md, Literature/Fermentation.md" in graph_health.render(sample())


@pytest.mark.parametrize("failing, code", [(False, 0), (True, 1)])
def test_exit_code_follows_the_checks(monkeypatch, tmp_path, failing, code, fake_graph_client):
    from vaultgraph import cli

    s = sample()
    if failing:
        s.checks["check_self_loops"] = [{"path": "Evergreen/A.md", "type": "LINKS_TO"}]
    written = []
    monkeypatch.setattr(graph_health, "collect", lambda client, settings: s)
    monkeypatch.setattr(graph_health, "write", lambda result, path: written.append(path) or path)
    monkeypatch.setenv("VAULTGRAPH_VAULT_PATH", str(tmp_path))
    result = CliRunner().invoke(cli.app, ["graph-health"])
    assert result.exit_code == code, result.output
    assert [p.name for p in written] == ["graph-health.md"]
    assert ("Check failed: Self-loops (1 rows)" in result.output) == failing
