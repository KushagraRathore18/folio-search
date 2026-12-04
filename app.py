"""Flask API and web UI for the Mini Search Engine."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter
from uuid import uuid4

from flask import Flask, jsonify, render_template, request

from engine import SearchEngine
from loader import load_directory
from setup_demo_data import create_demo_data
from snippets import generate_snippet


PROJECT_DIR = Path(__file__).resolve().parent


def _resolve_folder(folder_path: str) -> Path:
    try:
        folder = Path(folder_path).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"Invalid folder path: {folder_path}") from exc
    return folder if folder.is_absolute() else PROJECT_DIR / folder


def create_app(default_folder: str | Path | None = None) -> Flask:
    app = Flask(__name__)
    if default_folder is None:
        folder = PROJECT_DIR / "sample_notes"
        if not folder.exists():
            create_demo_data()
        display_path = "./sample_notes"
    else:
        folder = _resolve_folder(str(default_folder))
        display_path = str(default_folder)

    loaded = load_directory(str(folder))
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
            initial_index={
                "folder_path": active["folder_path"],
                "indexed_count": len(active["engine"].documents),
                "skipped": active["skipped"],
            },
        )

    @app.post("/api/index")
    def index_folder():
        nonlocal state
        payload = request.get_json(silent=True)
        folder_path = payload.get("folder_path") if isinstance(payload, dict) else None
        if not isinstance(folder_path, str) or not folder_path.strip():
            return jsonify({"error": "Provide a non-empty folder_path."}), 400

        started = perf_counter()
        try:
            loaded_folder = load_directory(str(_resolve_folder(folder_path)))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        # Build the replacement completely before switching the active index.
        next_engine = SearchEngine(loaded_folder["documents"])
        replacement = {
            "revision": uuid4().hex,
            "engine": next_engine,
            "skipped": loaded_folder["skipped"],
            "folder_path": folder_path,
        }
        state = replacement
        return jsonify(
            {
                "indexed_count": len(next_engine.documents),
                "revision": replacement["revision"],
                "skipped": loaded_folder["skipped"],
                "elapsed_ms": round((perf_counter() - started) * 1000, 2),
            }
        )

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
