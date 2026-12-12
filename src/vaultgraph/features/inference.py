"""Logical inference: relations inferred by rules from the ones already written.

Each rule is one query returning candidates only; nothing is written. The line to
paste into note A is built in Python, so it can be tested without Neo4j.
"""

from __future__ import annotations

from pydantic import BaseModel

from vaultgraph.features.common import Rows
from vaultgraph.graph.client import GraphClient
from vaultgraph.text import note_title

# rule -> (title, pattern, relation key suggested in note A)
RULES: dict[str, tuple[str, str, str]] = {
    "instance_belong": ("Instance belongs where its class belongs", "A instance-of B, B belong-to C", "belong-to"),
    "belong_chain": ("Belonging is transitive", "A belong-to B, B belong-to C", "belong-to"),
    "lead_chain": ("Causes chain", "A lead-to B, B lead-to C", "lead-to"),
}


class RuleRow(BaseModel):
    a: str
    b: str
    c: str
    suggest: str  # the line to paste into note A


class Rule(BaseModel):
    rule: str
    title: str
    pattern: str
    relation: str
    rows: list[RuleRow]


def suggestion(rule: str, c_path: str) -> str:
    """The line to paste into note A, e.g. `(belong-to:: [[Plant Biology]])`."""
    return f"({RULES[rule][2]}:: [[{note_title(c_path)}]])"


def rule_candidates(client: GraphClient) -> dict[str, Rows]:
    return {
        rule: [{**r, "suggest": suggestion(rule, r["c"])} for r in client.run_named(f"inference/{rule}")]
        for rule in RULES
    }


def rules(client: GraphClient) -> list[Rule]:
    """Every rule with the relations it suggests, the rules that found none included."""
    found = rule_candidates(client)
    return [
        Rule(rule=rule, title=title, pattern=pattern, relation=relation, rows=found.get(rule, []))
        for rule, (title, pattern, relation) in RULES.items()
    ]
