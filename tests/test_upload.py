from io import BytesIO
from pathlib import Path
import sys

import pytest
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from loader import load_directory, MAX_FILE_BYTES
import loader


PDF = Path(__file__).resolve().parents[1] / "demo_notes" / "Observing the sky.pdf"


@pytest.fixture
def client(tmp_path):
    return create_app(upload_dir=tmp_path / "uploaded_notes").test_client()


def upload(client, *notes):
    files = [(BytesIO(content), name) for name, content in notes]
    return client.post("/api/upload", data={"files": files})


def test_append_and_reopen_after_restart(client, tmp_path):
    previous = client.get("/api/search?q=python").json["revision"]
    response = upload(client, ("One note.txt", b"galaxy"))
    assert response.json["added"] == ["One note.txt"]
    assert response.json["revision"] != previous
    assert client.get("/api/document", query_string={"name": "One note.txt", "revision": previous}).status_code == 409
    result = upload(client, ("second.md", b"# galaxy"), ("One note.txt", b"replacement")).json
    assert result["indexed_count"] == 2
    assert "already exists" in result["rejected"][0]["reason"]
    assert client.get("/api/document?name=One+note.txt").json["content"] == "galaxy"
    fresh = create_app(upload_dir=tmp_path / "uploaded_notes").test_client()
    assert fresh.post("/api/index", json={"folder_path": "./uploaded_notes"}).json["indexed_count"] == 2
    assert fresh.get("/api/search?q=galaxy").json["count"] == 2


@pytest.mark.parametrize("name,content,reason", [
    ("empty.txt", b"", "Empty"), ("spaces.md", b" \n", "Whitespace"),
    ("encoding.txt", b"\xff", "non-UTF8"), ("binary.txt", b"a\x00b", "Binary"),
    ("slide.pptx", b"text", "Supported files"), ("../escape.txt", b"x", "Unsafe"),
    ("C:\\outside.txt", b"x", "Unsafe"), ("CON.txt", b"x", "Unsafe"),
    ("fake.pdf", b"hello", "Invalid PDF"), ("broken.pdf", b"%PDF-broken", "PDF"),
    pytest.param("large.txt", b"x" * (MAX_FILE_BYTES + 1), "10 MiB", id="oversize"),
])
def test_rejection_preserves_index(client, tmp_path, name, content, reason):
    before = client.get("/api/search?q=python").json
    data = upload(client, (name, content)).json
    assert data["added"] == []
    assert reason in data["rejected"][0]["reason"]
    after = client.get("/api/search?q=python").json
    assert after["revision"] == before["revision"]
    assert after["results"] == before["results"]
    assert list((tmp_path / "uploaded_notes").iterdir()) == []


def test_request_and_file_count_limits(client):
    assert upload(client, *[(f"{i}.txt", b"x") for i in range(11)]).status_code == 400
    client.application.config["MAX_CONTENT_LENGTH"] = 1024
    assert upload(client, ("note.txt", b"x" * 1024)).status_code == 413


def test_mixed_formats_share_ranking_and_reader(client, tmp_path):
    original = PDF.read_bytes()
    data = upload(client, (PDF.name, original), ("notes.md", b"# parallax"),
                  ("notes.txt", b"parallax"), ("invalid.bin", b"skip")).json
    assert data["indexed_count"] == 3
    assert data["rejected"][0]["filename"] == "invalid.bin"
    assert (tmp_path / "uploaded_notes" / PDF.name).read_bytes() == original
    results = client.get("/api/search?q=parallax").json["results"]
    assert [item["filename"] for item in results] == [PDF.name, "notes.md", "notes.txt"]
    assert "<mark>parallax</mark>" in results[0]["snippet"].lower()
    assert client.get("/api/search?q=diffraction+grating").json["results"][0]["explanation"]["phrase_boosted"]
    text = client.get("/api/document", query_string={"name": PDF.name}).json["content"]
    assert "parallax" in text and "\n\n" in text and "diffraction" in text
    assert any(doc["content"] == text for doc in load_directory(str(tmp_path / "uploaded_notes"))["documents"])


@pytest.mark.parametrize("kind,reason", [("blank", "no searchable text"), ("encrypted", "Encrypted"),
                                          ("pages", "page"), ("text", "text limit")])
def test_pdf_limits_and_unreadable_pdfs(client, monkeypatch, kind, reason):
    buffer = BytesIO()
    if kind in {"blank", "encrypted"}:
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        if kind == "encrypted":
            writer.encrypt("secret")
        writer.write(buffer)
        content = buffer.getvalue()
    else:
        monkeypatch.setattr(loader, "MAX_PDF_PAGES" if kind == "pages" else "MAX_PDF_CHARS", 1)
        content = PDF.read_bytes()
    result = upload(client, ("note.pdf", content)).json
    assert not result["added"]
    assert reason in result["rejected"][0]["reason"]


def test_upload_symlinks_are_never_overwritten(client, tmp_path):
    folder = tmp_path / "uploaded_notes"
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        folder.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    assert upload(client, ("note.txt", b"new")).status_code == 400
    assert not list(outside.iterdir())
    folder.unlink()
    folder.mkdir()
    (folder / "link.txt").symlink_to(outside / "missing.txt")
    assert not upload(client, ("link.txt", b"new")).json["added"]
    assert not list(outside.iterdir())
