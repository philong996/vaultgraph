from vaultgraph.ingestion.resolver import resolve_target

SYN = "Evergreen/Synthetic - Parser edge cases.md"


def test_duplicate_title_shortest_path_wins(index):
    assert resolve_target(index, "Fermentation", SYN) == ("note", "Evergreen/Fermentation.md")
    assert index.duplicate_titles() == {
        "fermentation": ["Evergreen/Fermentation.md", "Literature/Fermentation.md"]
    }


def test_path_links(index):
    assert resolve_target(index, "Literature/Fermentation", SYN) == ("note", "Literature/Fermentation.md")
    assert resolve_target(index, "Evergreen/Fermentation", SYN) == ("note", "Evergreen/Fermentation.md")
    assert resolve_target(index, "Nowhere/Fermentation", SYN) == ("unresolved", None)


def test_case_insensitive_and_nfd(index):
    import unicodedata

    nfd = unicodedata.normalize("NFD", "CÀ PHÊ phin - phin coffee")
    assert resolve_target(index, nfd, SYN) == ("note", "Evergreen/Cà phê phin - Phin coffee.md")


def test_aliases_are_not_used(index):
    # "phin coffee" is an alias of Cà phê phin - Phin coffee; Obsidian doesn't resolve by alias.
    assert resolve_target(index, "phin coffee", SYN) == ("unresolved", None)


def test_dropped_targets(index):
    assert resolve_target(index, "Solar System diagram.excalidraw", SYN)[0] == "dropped_excluded"
    assert resolve_target(index, "Template - Reference Note", SYN)[0] == "dropped_excluded"
    assert resolve_target(index, "2019", SYN)[0] == "dropped_excluded"  # Plan-Journal/
    assert resolve_target(index, "soil layers.png", SYN)[0] == "dropped_non_note"


def test_self_link(index):
    assert resolve_target(index, "", SYN) == ("self", SYN)


def test_record_resolution(records):
    rec = records[SYN]
    by_target = {lk.target: lk.resolution for lk in rec.links}
    assert by_target["soil layers.png"] == "dropped_non_note"
    assert by_target["Concept To Research Later"] == "unresolved"
    assert rec.node.unresolved_targets == ["concept to research later"]
    assert all(r.resolution == "note" for r in rec.typed_relations)
