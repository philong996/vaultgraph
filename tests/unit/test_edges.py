"""What wrote an edge and where: the pure parts of edges.py."""

from __future__ import annotations

from vaultgraph.features.edges import frontmatter_fields, kind_of, origin_of


def test_kind_of_link_relation_and_configured_frontmatter_type(settings):
    fields = frontmatter_fields(settings)
    assert fields["AUTHORED_BY"] == "author" and fields["INVOLVES"] == "people"
    assert kind_of("LINKS_TO", fields) == "link"
    assert kind_of("BELONG_TO", fields) == "relation"
    assert kind_of("AUTHORED_BY", fields) == "frontmatter"


def test_origin_of_sections():
    assert origin_of("link", ["Notes", "Notes > Detail"]) == "body"
    assert origin_of("link", [""]) == "body"  # text before the first heading
    assert origin_of("link", ["frontmatter: author"]) == "frontmatter"
    assert origin_of("link", ["frontmatter: author", "Summary"]) == "both"
    assert origin_of("relation", []) == "body"
    assert origin_of("frontmatter", []) == "frontmatter"
