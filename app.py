"""Flask API and web UI for the Mini Search Engine."""

from __future__ import annotations

from io import BytesIO
from os import getenv
from pathlib import Path, PureWindowsPath
from secrets import token_hex
from threading import Lock
from time import monotonic, perf_counter
from uuid import uuid4

from flask import Flask, jsonify, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from engine import SearchEngine, TOKEN_PATTERN
from loader import MAX_FILE_BYTES, load_directory, read_document
from setup_demo_data import DEMO_NOTES, create_demo_data
from snippets import generate_snippet


PROJECT_DIR = Path(__file__).resolve().parent
HOSTED_FILE_BYTES = 2 * 1024 * 1024
HOSTED_REQUEST_BYTES = 5 * 1024 * 1024
HOSTED_BATCH_FILES = 4
HOSTED_MAX_DOCUMENTS = 6
HOSTED_MAX_VISITORS = 8
HOSTED_MAX_CHARS = 200_000
HOSTED_MAX_TOKENS = 32_000
HOSTED_IDLE_SECONDS = 20 * 60
HOSTED_UPLOAD_INTERVAL = 3


def _resolve_folder(folder_path: str) -> Path:
    try:
        folder = Path(folder_path).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Invalid folder path: {folder_path}") from exc
    return folder if folder.is_absolute() else PROJECT_DIR / folder


def validate_upload(file, name, *, hosted=False):
    # Allow a plain filename (including spaces and Unicode), never a path.
    if (not name or name.startswith(".") or name != name.strip() or name.endswith(".")
            or any(c in '/\\:*?"<>|' or not c.isprintable() for c in name)
            or PureWindowsPath(name).is_reserved() or len(name.encode("utf-8")) > 240):
        raise ValueError("Unsafe filename. Rename the file and try again.")
    if Path(name).suffix.lower() not in {".txt", ".md", ".pdf"}:
        raise ValueError("Supported files are TXT, Markdown and text-based PDF.")
    limit = HOSTED_FILE_BYTES if hosted else MAX_FILE_BYTES
    data = file.stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"File exceeds {limit // (1024 * 1024)} MiB.")
    if Path(name).suffix.lower() != ".pdf" and any(byte < 32 and byte not in (9, 10, 13) for byte in data):
        raise ValueError("Binary content is not supported as text.")
    return data, read_document(BytesIO(data), name, hosted=hosted)


def save_upload(file, name, folder):
    data, content = validate_upload(file, name)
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
    if demo_mode:
        app.config.update(
            SECRET_KEY=getenv("FOLIO_SESSION_SECRET") or token_hex(32),
            SESSION_COOKIE_NAME="folio_visit",
            SESSION_COOKIE_SECURE=True,
            SESSION_COOKIE_HTTPONLY=True,
            SESSION_COOKIE_SAMESITE="Lax",
            MAX_CONTENT_LENGTH=HOSTED_REQUEST_BYTES,
            MAX_FORM_PARTS=HOSTED_BATCH_FILES,
        )
        if getenv("RENDER") == "true":
            # Render terminates HTTPS before passing requests to Gunicorn.
            app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)

        @app.before_request
        def protect_hosted_writes():
            if request.method == "POST" and request.headers.get("Origin") != request.host_url.rstrip("/"):
                return jsonify(error="Send changes from the Folio page."), 403

        @app.after_request
        def prevent_shared_caching(response):
            if request.path == "/" or request.path.startswith("/api/"):
                response.headers["Cache-Control"] = "private, no-store"
            return response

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
    visitors = {}
    empty_engine = SearchEngine([])

    def current_visitor():
        """Call under index_lock so writes and expiration cannot overlap."""
        now = monotonic()
        for key, visitor in list(visitors.items()):
            if now - visitor["touched"] >= HOSTED_IDLE_SECONDS:
                del visitors[key]
        # Flask signs the cookie. The cookie holds only a random lookup key.
        if "visitor" not in session:
            session["visitor"] = token_hex(32)
        visitor = visitors.get(session["visitor"])
        if visitor is not None:
            visitor["touched"] = now
        return visitor

    def hosted_index(visitor):
        collection = visitor["collection"] if visitor else "samples"
        engine = visitor["engine"] if collection == "uploads" else state["engine"]
        return {"engine": engine, "collection": collection, "skipped": [],
                "revision": visitor["revision"] if visitor else state["revision"]}

    def active_index():
        if not demo_mode:
            return state
        with index_lock:
            return hosted_index(current_visitor())

    def index_status(active):
        location = "collection" if demo_mode else "folder_path"
        return {location: active[location], "indexed_count": len(active["engine"].documents),
                "revision": active["revision"], "skipped": active["skipped"]}

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            demo_mode=demo_mode,
            initial_index=index_status(active_index()),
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
        if demo_mode:
            return jsonify(error="Upload limit exceeded. Use at most 4 files and 5 MiB per request."), 413
        return jsonify(error="Upload limit exceeded. Use at most 10 files and 32 MiB per request."), 413

    @app.post("/api/index")
    def index_folder():
        payload = request.get_json(silent=True)
        if demo_mode:
            if not isinstance(payload, dict) or set(payload) != {"collection"}:
                return jsonify(error="Folder indexing is unavailable online."), 403
            collection = payload["collection"]
            if collection not in ("samples", "uploads"):
                return jsonify(error="Choose Sample notes or My uploaded notes."), 400
            with index_lock:
                visitor = current_visitor()
                if collection == "uploads" and (not visitor or not visitor["engine"].documents):
                    return jsonify(error="Add notes before opening My uploaded notes."), 409
                if visitor and collection != visitor["collection"]:
                    visitor.update(collection=collection, revision=uuid4().hex)
                return jsonify(index_status(hosted_index(visitor)))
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

    @app.post("/api/clear")
    def clear_notes():
        if not demo_mode:
            return jsonify(error="This action is for temporary online notes."), 404
        with index_lock:
            visitor = current_visitor()
            if visitor:
                visitor.update(engine=empty_engine, collection="samples", revision=uuid4().hex)
            return jsonify(index_status(hosted_index(visitor)))

    def upload_to_visitor(files):
        with index_lock:
            visitor = current_visitor()
            now = monotonic()
            if visitor is None:
                if len(visitors) >= HOSTED_MAX_VISITORS:
                    return jsonify(error="Online uploads are busy. Try again later."), 503
                visitor = {"engine": empty_engine, "collection": "samples",
                           "revision": state["revision"], "touched": now, "last_upload": None}
                visitors[session["visitor"]] = visitor
            last_upload = visitor["last_upload"]
            if last_upload is not None and now - last_upload < HOSTED_UPLOAD_INTERVAL:
                return jsonify(error="Wait a few seconds before uploading again."), 429
            visitor["last_upload"] = now

            documents = visitor["engine"].documents.copy()
            total_chars = sum(len(text) for text in documents.values())
            total_tokens = sum(len(TOKEN_PATTERN.findall(text.lower())) for text in documents.values())
            added = []
            rejected = []
            for file in files:
                name = file.filename or ""
                try:
                    if name in documents:
                        raise ValueError("A file with this name already exists.")
                    if len(documents) >= HOSTED_MAX_DOCUMENTS:
                        raise ValueError("An online collection can hold at most 6 notes.")
                    _, content = validate_upload(file, name, hosted=True)
                    if total_chars + len(content) > HOSTED_MAX_CHARS:
                        raise ValueError("This file would exceed the collection's text limit.")
                    size = len(TOKEN_PATTERN.findall(content.lower()))
                    if total_tokens + size > HOSTED_MAX_TOKENS:
                        raise ValueError("This file would exceed the collection's word limit.")
                except ValueError as exc:
                    rejected.append({"filename": name, "reason": str(exc)})
                    continue
                documents[name] = content
                total_chars += len(content)
                total_tokens += size
                added.append(name)

            if added:
                engine = SearchEngine([{"filename": name, "content": text} for name, text in documents.items()])
                visitor.update(engine=engine, collection="uploads", revision=uuid4().hex)
            return jsonify(**index_status(hosted_index(visitor)), added=added, rejected=rejected)

    @app.post("/api/upload")
    def upload():
        # A local browser should submit files only from Folio's own page.
        origin = request.headers.get("Origin")
        if origin and origin != request.host_url.rstrip("/"):
            return jsonify(error="Open Folio to upload notes."), 403
        files = request.files.getlist("files")
        limit = HOSTED_BATCH_FILES if demo_mode else 10
        if not 1 <= len(files) <= limit or len(list(request.files.items(multi=True))) != len(files):
            return jsonify(error=f"Select between 1 and {limit} files using the files field."), 400
        if demo_mode:
            return upload_to_visitor(files)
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
        if demo_mode and len(query) > 200:
            return jsonify(error="Online searches can use up to 200 characters."), 400
        started = perf_counter()
        active = active_index()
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
                **({"index": index_status(active)} if demo_mode else {}),
            }
        )

    @app.get("/api/document")
    def document():
        active = active_index()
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
