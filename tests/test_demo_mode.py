from io import BytesIO
from pathlib import Path
from pypdf import PdfWriter
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
from app import create_app


ORIGIN = {"Origin": "https://localhost"}
PDF = Path(__file__).resolve().parents[1] / "demo_notes" / "Observing the sky.pdf"


def post(client, path, **kwargs):
    return client.post(path, base_url="https://localhost", headers=ORIGIN, **kwargs)


def upload(client, name, content):
    return post(client, "/api/upload", data={"files": (BytesIO(content), name)})


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_DEMO_MODE", "1")
    return create_app(upload_dir=tmp_path / "uploads").test_client()


def test_hosted_pdf_is_searchable_without_saving_an_original(hosted, tmp_path):
    result = upload(hosted, PDF.name, PDF.read_bytes())
    assert result.status_code == 200
    assert result.json["added"] == [PDF.name]
    assert result.json["collection"] == "uploads"
    assert "folder_path" not in result.json
    assert not (tmp_path / "uploads").exists()
    search = hosted.get("/api/search?q=diffraction+grating")
    assert search.json["results"][0]["filename"] == PDF.name
    assert search.json["results"][0]["explanation"]["phrase_boosted"]
    assert "private" in search.headers["Cache-Control"]
    assert "no-store" in search.headers["Cache-Control"]
    note = hosted.get("/api/document", query_string={"name": PDF.name, "revision": result.json["revision"]})
    assert "diffraction" in note.json["content"]


def test_hosted_demo_blocks_folder_indexing_and_preserves_revision(hosted, tmp_path):
    (tmp_path / "private.txt").write_text("unique private content", encoding="utf-8")
    before = hosted.get("/api/search?q=python").json
    for folder in (str(tmp_path), "./uploaded_notes", "./sample_notes"):
        response = post(hosted, "/api/index", json={"folder_path": folder})
        assert response.status_code == 403
        assert "Folder indexing is unavailable" in response.json["error"]
    after = hosted.get("/api/search?q=python").json
    assert before["count"] > 0
    assert after["revision"] == before["revision"]
    assert hosted.get("/api/document?name=private.txt").status_code == 404


def test_hosted_demo_indexes_only_named_teaching_files(monkeypatch, tmp_path):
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
    assert 'id="add-notes"' in page
    assert 'id="folder-path"' not in page


def test_explicitly_disabled_demo_mode_keeps_local_controls(monkeypatch, tmp_path):
    monkeypatch.setenv("FOLIO_DEMO_MODE", "0")
    client = create_app(upload_dir=tmp_path / "uploads").test_client()
    page = client.get("/").text
    assert 'id="add-notes"' in page
    assert 'id="index-form"' in page
    assert client.post("/api/index", json={"folder_path": str(tmp_path)}).status_code == 200
    response = client.post("/api/upload", data={"files": (BytesIO(b"local note"), "note.txt")})
    assert response.json["added"] == ["note.txt"]


def test_two_visitors_cannot_read_or_modify_each_others_notes(hosted):
    other = hosted.application.test_client()
    new = upload(hosted, "shared.txt", b"journal zircon").json
    assert other.get("/api/search?q=zircon").json["count"] == 0
    assert other.get("/api/document?name=shared.txt").status_code == 404
    assert other.get("/api/document", query_string={
        "name": "shared.txt", "revision": new["revision"]
    }).status_code == 409
    assert post(other, "/api/index", json={"collection": "uploads"}).status_code == 409
    assert post(other, "/api/index", json={"collection": "samples", "visitor": "someone"}).status_code == 403
    assert upload(other, "shared.txt", b"fieldwork cinnabar").json["added"] == ["shared.txt"]
    assert other.get("/api/document?name=shared.txt").json["content"] == "fieldwork cinnabar"
    post(other, "/api/clear", json={})
    assert hosted.get("/api/document?name=shared.txt").json["content"] == "journal zircon"
    assert hosted.get("/api/search?q=zircon").json["count"] == 1


def test_switch_and_clear_scope_revision_to_the_visitor(hosted):
    first = upload(hosted, "note.txt", b"zircon").json
    samples = post(hosted, "/api/index", json={"collection": "samples"}).json
    assert samples["indexed_count"] > 0 and samples["revision"] != first["revision"]
    assert hosted.get("/api/search?q=zircon").json["count"] == 0
    reopened = post(hosted, "/api/index", json={"collection": "uploads"}).json
    assert reopened["indexed_count"] == 1 and reopened["revision"] != samples["revision"]
    cleared = post(hosted, "/api/clear", json={}).json
    assert cleared["collection"] == "samples" and cleared["revision"] != reopened["revision"]
    assert post(hosted, "/api/index", json={"collection": "uploads"}).status_code == 409
    assert hosted.get("/api/document?name=note.txt").status_code == 404


def test_hosted_session_cookie_and_write_origin(hosted):
    response = hosted.get("/", base_url="https://localhost")
    assert all(flag in response.headers["Set-Cookie"] for flag in ("Secure", "HttpOnly", "SameSite=Lax"))
    assert "visitor" not in response.text
    for headers in ({}, {"Origin": "https://unrelated.example"}):
        for path in ("/api/upload", "/api/index", "/api/clear"):
            assert hosted.post(path, base_url="https://localhost", headers=headers).status_code == 403


def test_render_https_origin_is_accepted_behind_the_proxy(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("FOLIO_DEMO_MODE", "1")
    response = create_app().test_client().post(
        "/api/index",
        base_url="http://folio.example",
        headers={"Origin": "https://folio.example", "X-Forwarded-Proto": "https"},
        json={"collection": "samples"},
    )
    assert response.status_code == 200


@pytest.mark.parametrize("name,content", [("note.pdf", b"bad pdf"), ("note.exe", b"bad type"), ("note.txt", b"")])
def test_hosted_rejects_invalid_uploads(hosted, name, content):
    before = hosted.get("/api/search?q=python").json
    result = upload(hosted, name, content).json
    assert result["added"] == [] and result["rejected"][0]["reason"]
    assert result["collection"] == "samples" and result["revision"] == before["revision"]


def test_oversized_uploads_and_batches(hosted):
    size = app.HOSTED_FILE_BYTES
    result = upload(hosted, "big.txt", b"x" * (size + 1)).json
    assert "2 MiB" in result["rejected"][0]["reason"]
    for count, data in ((5, b"short"), (3, b"x" * size)):
        files = [(BytesIO(data), f"{index}.txt") for index in range(count)]
        assert post(hosted, "/api/upload", data={"files": files}).status_code == 413


@pytest.mark.parametrize("limit,reason", [
    ("HOSTED_MAX_DOCUMENTS", "6 notes"),
    ("HOSTED_MAX_CHARS", "text limit"),
    ("HOSTED_MAX_TOKENS", "word limit"),
])
def test_hosted_collection_capacity(hosted, monkeypatch, limit, reason):
    monkeypatch.setattr(app, limit, 1)
    files = [(BytesIO(b"x"), "one.txt"), (BytesIO(b"x"), "two.txt")]
    result = post(hosted, "/api/upload", data={"files": files}).json
    assert result["added"] == ["one.txt"]
    assert reason in result["rejected"][0]["reason"]


def test_hosted_pdf_page_limit(hosted):
    writer = PdfWriter()
    for _ in range(51):
        writer.add_blank_page(width=128, height=128)
    output = BytesIO()
    writer.write(output)
    assert "50-page limit" in upload(hosted, "long.pdf", output.getvalue()).json["rejected"][0]["reason"]


def test_hosted_upload_throttle(hosted, monkeypatch):
    clock = [10]
    monkeypatch.setattr(app, "monotonic", lambda: clock[0])
    assert upload(hosted, "first.txt", b"zircon").json["added"]
    assert upload(hosted, "next.txt", b"zircon").status_code == 429
    clock[0] += app.HOSTED_UPLOAD_INTERVAL
    assert upload(hosted, "next.txt", b"zircon").json["indexed_count"] == 2


def test_session_capacity_recovers_after_inactivity(hosted, monkeypatch):
    clock = [500]
    monkeypatch.setattr(app, "monotonic", lambda: clock[0])
    monkeypatch.setattr(app, "HOSTED_MAX_VISITORS", 1)
    other = hosted.application.test_client()
    stale = upload(hosted, "mine.txt", b"zircon").json
    assert upload(other, "theirs.txt", b"spectrum").status_code == 503
    assert other.get("/api/search?q=python").json["count"] > 0
    clock[0] += app.HOSTED_IDLE_SECONDS
    assert upload(other, "theirs.txt", b"spectrum").json["added"] == ["theirs.txt"]
    assert hosted.get("/api/search?q=zircon").json["index"]["collection"] == "samples"
    assert hosted.get("/api/document?name=mine.txt").status_code == 404
    assert hosted.get("/api/document", query_string={"name": "mine.txt", "revision": stale["revision"]}).status_code == 409
