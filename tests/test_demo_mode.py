from io import BytesIO
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_DEMO_MODE", "1")
    return create_app(upload_dir=tmp_path / "uploads").test_client()


def test_hosted_demo_blocks_uploads_before_creating_storage(hosted, tmp_path):
    response = hosted.post("/api/upload", data={"files": (BytesIO(b"private note"), "note.txt")})
    assert response.status_code == 403
    assert "Uploads are unavailable" in response.json["error"]
    assert not (tmp_path / "uploads").exists()


def test_hosted_demo_blocks_folder_indexing_and_preserves_revision(hosted, tmp_path):
    (tmp_path / "private.txt").write_text("unique private content", encoding="utf-8")
    before = hosted.get("/api/search?q=python").json
    for folder in (str(tmp_path), "./uploaded_notes", "./sample_notes"):
        response = hosted.post("/api/index", json={"folder_path": folder})
        assert response.status_code == 403
        assert "Folder indexing is unavailable" in response.json["error"]
    after = hosted.get("/api/search?q=python").json
    assert before["count"] > 0
    assert after["revision"] == before["revision"]
    assert hosted.get("/api/document?name=private.txt").status_code == 404


def test_hosted_demo_indexes_only_named_teaching_files(monkeypatch, tmp_path):
    import app

    bundled = tmp_path / "sample_notes"
    bundled.mkdir()
    (bundled / "01_python_basics.txt").write_text("python", encoding="utf-8")
    (bundled / "extra.txt").write_text("private python", encoding="utf-8")
    monkeypatch.setattr(app, "PROJECT_DIR", tmp_path)
    monkeypatch.setenv("FOLIO_DEMO_MODE", "true")
    client = create_app(default_folder=tmp_path / "unused").test_client()
    assert [item["filename"] for item in client.get("/api/search?q=python").json["results"]] == [
        "01_python_basics.txt"
    ]
    assert client.get("/api/document?name=extra.txt").status_code == 404
    page = client.get("/").text
    assert "Online demo" in page
    assert 'id="add-notes"' not in page
    assert 'id="index-form"' not in page


def test_explicitly_disabled_demo_mode_keeps_local_controls(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_DEMO_MODE", "0")
    client = create_app(upload_dir=tmp_path / "uploads").test_client()
    page = client.get("/").text
    assert 'id="add-notes"' in page
    assert 'id="index-form"' in page
    assert client.post("/api/index", json={"folder_path": str(tmp_path)}).status_code == 200
    response = client.post("/api/upload", data={"files": (BytesIO(b"local note"), "note.txt")})
    assert response.json["added"] == ["note.txt"]
