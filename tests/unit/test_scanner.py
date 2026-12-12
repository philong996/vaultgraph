import unicodedata

from vaultgraph.ingestion.scanner import classify, scan

INCLUDE = ["Evergreen", "Literature", "Reference", "Artifact"]
EXCLUDE = ["*.excalidraw.md", "Reference/Template - Reference Note.md"]


def test_classify():
    assert classify("Evergreen/A.md", INCLUDE, EXCLUDE) == "note"
    assert classify("Artifact/Drawing.excalidraw.md", INCLUDE, EXCLUDE) == "excluded_note"
    assert classify("Reference/Template - Reference Note.md", INCLUDE, EXCLUDE) == "excluded_note"
    assert classify("Plan-Journal/Daily/2026-01-01.md", INCLUDE, EXCLUDE) == "excluded_note"
    assert classify("README.md", INCLUDE, EXCLUDE) == "excluded_note"
    assert classify("Utilities/Attachment/x.png", INCLUDE, EXCLUDE) == "non_note"


def test_fixture_vault_kinds(files):
    kinds = {f.path: f.kind for f in files}
    assert kinds["Evergreen/Photosynthesis.md"] == "note"
    assert kinds["Artifact/Solar System diagram.excalidraw.md"] == "excluded_note"
    assert kinds["Reference/Template - Reference Note.md"] == "excluded_note"
    assert kinds["Plan-Journal/Years/2019.md"] == "excluded_note"
    assert kinds["Utilities/Attachment/soil layers.png"] == "non_note"


def test_scan_normalizes_nfd_names_and_skips_dot_folders(tmp_path):
    nfd_name = unicodedata.normalize("NFD", "Cà phê phin - Phin coffee.md")
    (tmp_path / "Evergreen").mkdir()
    (tmp_path / "Evergreen" / nfd_name).write_text("# Notes\nx\n", encoding="utf-8")
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "app.md").write_text("x", encoding="utf-8")
    (tmp_path / ".idea").mkdir()
    (tmp_path / ".idea" / "copy.md").write_text("x", encoding="utf-8")

    files = scan(tmp_path, INCLUDE, EXCLUDE)
    assert [f.path for f in files] == ["Evergreen/Cà phê phin - Phin coffee.md"]
    assert files[0].abs_path.exists()
