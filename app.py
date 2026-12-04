"""Flask API and web UI for the Mini Search Engine."""

from __future__ import annotations

from io import BytesIO
from os import getenv
from pathlib import Path, PureWindowsPath
from threading import Lock
from time import perf_counter
from uuid import uuid4

from flask import Flask, jsonify, render_template, request

from engine import SearchEngine
from loader import MAX_FILE_BYTES, load_directory, read_document
from setup_demo_data import DEMO_NOTES, create_demo_data
from snippets import generate_snippet


PROJECT_DIR = Path(__file__).resolve().parent


def _resolve_folder(folder_path: str) -> Path:
    try:
        folder = Path(folder_path).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Invalid folder path: {folder_path}") from exc
    return folder if folder.is_absolute() else PROJECT_DIR / folder


def save_upload(file, name, folder):
    # Allow a plain filename (including spaces and Unicode), never a path.
    if (not name or name.startswith(".") or name != name.strip() or name.endswith(".")
            or any(c in '/\\:*?"<>|' or not c.isprintable() for c in name)
            or PureWindowsPath(name).is_reserved() or len(name.encode("utf-8")) > 240):
        raise ValueError("Unsafe filename. Rename the file and try again.")
    if Path(name).suffix.lower() not in {".txt", ".md", ".pdf"}:
        raise ValueError("Supported files are TXT, Markdown and text-based PDF.")
    data = file.stream.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("File exceeds 10 MiB.")
    if Path(name).suffix.lower() != ".pdf" and any(byte < 32 and byte not in (9, 10, 13) for byte in data):
        raise ValueError("Binary content is not supported as text.")
    content = read_document(BytesIO(data), name)
    destination = folder / name
    try:
        output = destination.open("xb")  # Exclusive creation also rejects an existing symlink.
    except FileExistsError:
        raise ValueError("A file with this name already exists.") from None
    try:
        with output:
            output.write(data)
    except OSError:
        destination.unlink(missing_ok=True)
        raise
    return content


def create_app(default_folder: str | Path | None = None, upload_dir=None) -> Flask:
    app = Flask(__name__)
    demo_mode = getenv("FOLIO_DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}
    app.config.update(MAX_CONTENT_LENGTH=32 * 1024 * 1024, MAX_FORM_PARTS=20)
    uploads = Path(upload_dir) if upload_dir is not None else PROJECT_DIR / "uploaded_notes"
    uploads = uploads.parent.resolve() / uploads.name
    index_lock = Lock()  # Index changes from two tabs must finish one at a time.

    def uploads_folder():
        if uploads.is_symlink() or uploads.resolve() != uploads.absolute():
            raise ValueError("The upload folder must be a local directory, not a link.")
        uploads.mkdir(exist_ok=True)
        return uploads

    if demo_mode or default_folder is None:
        folder = PROJECT_DIR / "sample_notes"
        if not folder.exists():
            create_demo_data()
        display_path = "./sample_notes"
    else:
        folder = _resolve_folder(str(default_folder))
        display_path = str(default_folder)

    # The hosted demo reads only the teaching files named in the sample-data script.
    loaded = load_directory(str(folder), allowed_names=DEMO_NOTES if demo_mode else None)
    state = {
        "revision": uuid4().hex,
        "engine": SearchEngine(loaded["documents"]),
        "skipped": loaded["skipped"],
        "folder_path": display_path,
    }

    @app.get("/")
    def index():
        active = state
        return render_template(
            "index.html",
            demo_mode=demo_mode,
            initial_index={
                "folder_path": active["folder_path"],
                "indexed_count": len(active["engine"].documents),
                "skipped": active["skipped"],
            },
        )

    def activate(collection, path, started):
        nonlocal state
        engine = SearchEngine(collection["documents"])
        revision = uuid4().hex
        state = {"engine": engine, "revision": revision, "skipped": collection["skipped"],
                 "folder_path": path}
        return {"indexed_count": len(engine.documents), "revision": revision,
                "skipped": collection["skipped"], "folder_path": path,
                "elapsed_ms": round((perf_counter() - started) * 1000, 2)}

    @app.errorhandler(413)
    def request_too_large(error):
        return jsonify(error="Upload limit exceeded. Use at most 10 files and 32 MiB per request."), 413

    @app.post("/api/index")
    def index_folder():
        if demo_mode:
            return jsonify(error="Folder indexing is unavailable in the online demo."), 403
        payload = request.get_json(silent=True)
        path = payload.get("folder_path") if isinstance(payload, dict) else None
        if not isinstance(path, str) or not path.strip():
            return jsonify(error="Provide a non-empty folder_path."), 400
        started = perf_counter()
        with index_lock:
            try:
                folder = uploads_folder() if path == "./uploaded_notes" else _resolve_folder(path)
                return jsonify(activate(load_directory(str(folder)), path, started))
            except (ValueError, OSError) as exc:
                return jsonify(error=str(exc)), 400

    @app.post("/api/upload")
    def upload():
        if demo_mode:
            return jsonify(error="Uploads are unavailable in the online demo."), 403
        # A local browser should submit files only from Folio's own page.
        origin = request.headers.get("Origin")
        if origin and origin != request.host_url.rstrip("/"):
            return jsonify(error="Open Folio to upload notes."), 403
        files = request.files.getlist("files")
        if not 1 <= len(files) <= 10 or len(list(request.files.items(multi=True))) != len(files):
            return jsonify(error="Select between 1 and 10 files using the files field."), 400
        started = perf_counter()
        added = []
        rejected = []
        with index_lock:
            try:
                folder = uploads_folder()
                collection = load_directory(str(folder))
                for file in files:
                    name = file.filename or ""
                    try:
                        content = save_upload(file, name, folder)
                    except (ValueError, OSError) as exc:
                        rejected.append({"filename": name, "reason": str(exc)})
                        continue
                    added.append(name)
                    collection["documents"].append({"filename": name, "content": content})
                if not added:
                    return jsonify(added=[], rejected=rejected)
                result = activate(collection, "./uploaded_notes", started)
            except (ValueError, OSError) as exc:
                for name in added:
                    (folder / name).unlink(missing_ok=True)
                return jsonify(error=str(exc)), 400
        return jsonify(**result, added=added, rejected=rejected)

    @app.get("/api/search")
    def search():
        query = request.args.get("q", "")
        started = perf_counter()
        active = state
        engine = active["engine"]
        matches = engine.search(query)
        results = [
            {
                "filename": match["filename"],
                "score": round(match["score"], 2),
                "match_count": match["match_count"],
                "explanation": match["explanation"],
                "snippet": generate_snippet(engine.documents[match["filename"]], query),
            }
            for match in matches["results"]
        ]
        return jsonify(
            {
                "query": query,
                "suggestion": engine.suggest_query(query),
                "revision": active["revision"],
                "status": matches["status"],
                "results": results,
                "count": len(results),
                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            }
        )

    @app.get("/api/document")
    def document():
        active = state
        revision = request.args.get("revision")
        if revision is not None and revision != active["revision"]:
            return jsonify({"error": "The index changed. Search again to refresh your results."}), 409

        name = request.args.get("name", "")
        content = active["engine"].documents.get(name)
        if content is None:
            return jsonify({"error": "Document is not in the active index."}), 404
        return jsonify({"filename": name, "content": content})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
