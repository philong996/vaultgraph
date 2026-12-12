"""Logical inference, without Neo4j."""

from vaultgraph.features.inference import suggestion


def test_suggestion_uses_the_title_of_c():
    assert suggestion("belong_chain", "Evergreen/Plant Biology.md") == "(belong-to:: [[Plant Biology]])"
    assert suggestion("lead_chain", "Evergreen/Vô Minh - Avijja.md") == "(lead-to:: [[Vô Minh - Avijja]])"
