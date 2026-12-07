import unicodedata

from vaultgraph.text import key, parse_link_inner, plain, relation_type, words


def test_key_equates_nfc_and_nfd():
    nfd = unicodedata.normalize("NFD", "Cà phê phin")
    assert nfd != "Cà phê phin"
    assert key(nfd) == key("Cà phê phin") == "cà phê phin"


def test_parse_link_forms():
    assert parse_link_inner("X").target == "X"
    t = parse_link_inner("X|display text")
    assert (t.target, t.subpath, t.display) == ("X", None, "display text")
    t = parse_link_inner("X#Heading")
    assert (t.target, t.subpath) == ("X", "Heading")
    t = parse_link_inner("Note#^blockid|text")
    assert (t.target, t.subpath, t.display) == ("Note", "^blockid", "text")
    t = parse_link_inner("Kitchen stations#Notes|no-heading")
    assert (t.target, t.subpath, t.display) == ("Kitchen stations", "Notes", "no-heading")


def test_parse_link_edge_cases():
    assert parse_link_inner("#^pur-1").target == ""
    assert parse_link_inner("Photosynthesis.md|p").target == "Photosynthesis"
    assert parse_link_inner("Recipe note\\|recipe").display == "recipe"
    assert parse_link_inner("folder/Note").target == "folder/Note"


def test_relation_type():
    assert relation_type("belong-to") == "BELONG_TO"
    assert relation_type("supports") == "SUPPORTS"


def test_plain_drops_case_and_accents_including_d_stroke():
    assert plain("Đường Tăng") == "duong tang"
    assert plain("CÀ PHÊ") == plain("cà phê") == "ca phe"
    assert words("  Phê   cà ") == ["phe", "ca"]
