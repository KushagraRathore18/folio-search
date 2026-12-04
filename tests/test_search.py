import math
import os
import sys
from pathlib import Path

import pytest

# The pytest console script adds the tests directory to the import path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from engine import SearchEngine
from loader import load_directory
from setup_demo_data import create_demo_data
from snippets import generate_snippet


def test_frequency_and_exact_phrase_raise_rank():
    engine = SearchEngine(
        [
            {"filename": "high_frequency.txt", "content": "python python python python"},
            {"filename": "low_frequency.txt", "content": "python"},
            {"filename": "phrase.txt", "content": "machine learning helps"},
            {"filename": "separate.txt", "content": "machine tools support learning"},
        ]
    )
    python_results = engine.search("python")["results"]
    assert [result["filename"] for result in python_results] == [
        "high_frequency.txt",
        "low_frequency.txt",
    ]
    assert python_results[0]["score"] == pytest.approx(4 * (math.log(5 / 3) + 1))
    phrase_results = engine.search("machine learning")["results"]
    assert phrase_results[0]["filename"] == "phrase.txt"
    assert phrase_results[0]["score"] == pytest.approx(2 * phrase_results[1]["score"])
    assert phrase_results[0]["match_count"] == 2
    assert engine.inverted_index["machine"]["phrase.txt"]["positions"] == [0]


def test_search_is_case_insensitive():
    engine = SearchEngine([{"filename": "note.txt", "content": "Python PYTHON python"}])
    assert engine.search("PYTHON") == engine.search("python")
    assert engine.search("python")["results"][0]["match_count"] == 3


def test_suggestion_is_optional_and_preserves_the_original_search(tmp_path):
    (tmp_path / "note.txt").write_text("Python search engine", encoding="utf-8")
    client = create_app(tmp_path).test_client()
    query = "PYTHON,  serch!"
    response = client.get("/api/search", query_string={"q": query}).get_json()
    assert response["query"] == query
    assert response["suggestion"] == "PYTHON,  search!"
    assert response["results"][0]["explanation"]["term_frequencies"] == {"python": 1}
    assert client.get("/api/search?q=serch").get_json()["results"] == []
    assert client.get("/api/search?q=pyhton+serach").get_json()["suggestion"] == "python search"


@pytest.mark.parametrize("query", ["Python SEARCH", "xylqvzzz", "py", "42", "", "..."])
def test_no_spelling_suggestion(query):
    engine = SearchEngine([{"filename": "note.txt", "content": "python search"}])
    assert engine.suggest_query(query) is None


def test_explanation_matches_weighted_score_and_phrase_boost(tmp_path):
    (tmp_path / "phrase.txt").write_text("go go home", encoding="utf-8")
    (tmp_path / "partial.txt").write_text("go", encoding="utf-8")
    client = create_app(tmp_path).test_client()
    phrase, partial = client.get("/api/search?q=go+go+home").get_json()["results"]

    # "go" occurs twice in the query. Only "home" is rare in this collection.
    home_rarity = 1 + math.log(3 / 2)
    assert phrase["score"] == round((2 * 2 + home_rarity) * 2, 2)
    assert phrase["match_count"] == 3
    assert phrase["explanation"] == {
        "term_frequencies": {"go": 2, "home": 1}, "distinct_terms": 2,
        "phrase_boosted": True, "phrase_multiplier": 2,
    }
    assert partial["score"] == 2
    assert partial["explanation"] == {
        "term_frequencies": {"go": 1}, "distinct_terms": 1,
        "phrase_boosted": False, "phrase_multiplier": 1,
    }


def test_query_with_only_stop_words_has_a_helpful_status(tmp_path):
    (tmp_path / "note.txt").write_text("the and from", encoding="utf-8")
    response = create_app(tmp_path).test_client().get("/api/search?q=THE+and+from")
    assert response.status_code == 200
    data = response.get_json()
    assert data["query"] == "THE and from"
    assert data["status"] == "stop_words_only"
    assert data["results"] == []
    assert data["suggestion"] is None


def test_stop_words_do_not_retrieve_documents_or_contribute_to_explanation():
    engine = SearchEngine([
        {"filename": "topic.txt", "content": "Python is fun, and Python is useful."},
        {"filename": "common.txt", "content": "How is the topic?"},
    ])
    plain = engine.search("python")
    mixed = engine.search("How is PYTHON")
    assert mixed == plain
    result, = mixed["results"]
    assert result["filename"] == "topic.txt"
    assert result["score"] == pytest.approx(2 * (1 + math.log(3 / 2)))
    assert result["match_count"] == 2
    assert result["explanation"]["term_frequencies"] == {"python": 2}
    assert result["explanation"]["distinct_terms"] == 1


def test_exact_phrase_requires_the_original_stop_word_positions():
    engine = SearchEngine([
        {"filename": "with_stop.txt", "content": "frequency of words"},
        {"filename": "without_stop.txt", "content": "frequency words"},
    ])
    exact, partial = engine.search("frequency of words")["results"]
    assert exact["filename"] == "with_stop.txt"
    assert exact["explanation"]["phrase_multiplier"] == 2
    assert exact["explanation"]["term_frequencies"] == {"frequency": 1, "words": 1}
    assert partial["explanation"]["phrase_multiplier"] == 1
    assert exact["score"] == 2 * partial["score"]

    exact, partial = engine.search("frequency words")["results"]
    assert exact["filename"] == "without_stop.txt"
    assert exact["explanation"]["phrase_boosted"] is True
    assert partial["explanation"]["phrase_boosted"] is False


def test_snippet_marks_full_phrase_but_ignores_standalone_stop_words():
    text = "The frequency of words and the frequency table."
    assert generate_snippet(text, "frequency of words") == (
        "The <mark>frequency of words</mark> and the <mark>frequency</mark> table."
    )
    assert generate_snippet(text, "frequency words") == (
        "The <mark>frequency</mark> of <mark>words</mark> and the <mark>frequency</mark> table."
    )
    assert generate_snippet(text, "the and of") == text


def test_spelling_suggestions_preserve_stop_words_and_exclude_them_as_candidates():
    engine = SearchEngine([{"filename": "note.txt", "content": "search thist with"}])
    assert engine.suggest_query("This serch") == "This search"
    assert engine.suggest_query("withs") is None


@pytest.mark.parametrize("query", ["", "   \n  ", "!@#$%^&*()[]*"])
def test_empty_and_punctuation_queries_return_status(query):
    engine = SearchEngine([{"filename": "note.txt", "content": "python"}])
    assert engine.search(query) == {"results": [], "status": "empty_query"}


def test_loader_reports_empty_binary_unreadable_and_subdirectory(tmp_path):
    create_demo_data(tmp_path)
    (tmp_path / "nested").mkdir()
    try:
        loaded = load_directory(str(tmp_path))
        assert len(loaded["documents"]) == (8 if os.name == "posix" else 9)
        reasons = {item["filename"]: item["reason"] for item in loaded["skipped"]}
        assert reasons["empty.txt"] == "Empty file"
        assert reasons["whitespace_only.txt"] == "Whitespace-only file"
        assert reasons["corrupted_binary.txt"] == "Unreadable encoding (binary or non-UTF8)"
        assert (tmp_path / "corrupted_binary.txt").read_bytes() == b"\x89PNG\r\n\x1a\n\xff\xfe\x00"
        assert reasons["nested"] == "Subdirectory (not indexed)"
        if os.name == "posix":
            assert reasons["locked_unreadable.txt"] == "Permission denied"
    finally:
        if os.name == "posix":
            (tmp_path / "locked_unreadable.txt").chmod(0o644)


def test_loader_rejects_invalid_paths(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        load_directory(str(tmp_path / "missing"))
    file_path = tmp_path / "note.txt"
    file_path.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="not a directory"):
        load_directory(str(file_path))


def test_snippet_escapes_html_and_marks_query():
    snippet = generate_snippet("<script>alert('python')</script> Python & databases", "python")
    assert "<script>" not in snippet
    assert "&lt;script&gt;" in snippet
    assert "<mark>python</mark>" in snippet
    assert "&amp;" in snippet


def test_snippet_prioritizes_exact_phrase():
    snippet = generate_snippet(
        "Machine tools are useful. Later, machine learning works here.",
        "machine learning",
        window_before=0,
        window_after=0,
    )
    assert snippet == "...<mark>machine learning</mark>..."


def test_snippet_uses_word_boundaries_and_leaves_escaped_entities_intact():
    text = "Machinery machine learningish. Later, Machine & Learning works."
    assert generate_snippet(text, "machine learning", 0, 0) == (
        "...<mark>Machine &amp; Learning</mark>..."
    )
    assert generate_snippet("& amp", "amp") == "&amp; <mark>amp</mark>"


def test_api_keeps_previous_index_on_invalid_folder(tmp_path):
    raw_text = "Python search engine\r\nSecond line"
    (tmp_path / "safe.txt").write_bytes(raw_text.encode("utf-8"))
    client = create_app(tmp_path).test_client()
    before = client.get("/api/search?q=python").get_json()
    assert before["count"] == 1

    response = client.post("/api/index", json={"folder_path": str(tmp_path / "missing")})
    assert response.status_code == 400
    assert "does not exist" in response.get_json()["error"]
    assert client.get("/api/search?q=python").get_json()["count"] == 1

    document = client.get("/api/document?name=safe.txt")
    assert document.status_code == 200
    assert document.get_json()["content"] == raw_text
    assert client.get("/api/document?name=../safe.txt").status_code == 404


def test_api_returns_safe_snippets_and_reindexes(tmp_path):
    first = tmp_path / "first"
    first.mkdir()
    (first / "note.txt").write_text("<b>Python</b> search", encoding="utf-8")
    second = tmp_path / "second"
    second.mkdir()
    (second / "other.md").write_text("Database search", encoding="utf-8")
    client = create_app(first).test_client()

    search = client.get("/api/search?q=PYTHON")
    assert search.status_code == 200
    data = search.get_json()
    assert data["status"] == "ok"
    assert data["count"] == 1
    assert data["results"][0]["score"] > 0
    assert "&lt;b&gt;<mark>Python</mark>&lt;/b&gt;" in data["results"][0]["snippet"]

    indexed = client.post("/api/index", json={"folder_path": str(second)})
    assert indexed.status_code == 200
    assert indexed.get_json()["indexed_count"] == 1
    assert client.get("/api/search?q=python").get_json()["status"] == "no_matches"
    assert client.get("/api/search?q=%21%40").get_json()["status"] == "empty_query"
    assert client.get("/api/document?name=note.txt").status_code == 404


def test_document_rejects_search_result_from_previous_index(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    (first / "shared.md").write_text("First Python note", encoding="utf-8")
    (second / "shared.md").write_text("Second Python note", encoding="utf-8")
    client = create_app(first).test_client()

    search = client.get("/api/search?q=python").get_json()
    selection = {"name": search["results"][0]["filename"], "revision": search["revision"]}
    assert client.get("/api/document", query_string=selection).get_json()["content"] == "First Python note"

    replaced = client.post("/api/index", json={"folder_path": str(second)})
    assert replaced.status_code == 200
    stale = client.get("/api/document", query_string=selection)
    assert stale.status_code == 409
    assert "content" not in stale.get_json()

    refreshed = client.get("/api/search?q=python").get_json()
    assert refreshed["revision"] == replaced.get_json()["revision"]
    selection["revision"] = refreshed["revision"]
    assert client.get("/api/document", query_string=selection).get_json()["content"] == "Second Python note"


def test_loader_skips_symlink_outside_folder_but_keeps_inside_link(tmp_path):
    folder = tmp_path / "notes"
    sibling = tmp_path / "notes-other"
    folder.mkdir()
    sibling.mkdir()
    inside = folder / "inside.md"
    outside = sibling / "outside.md"
    inside.write_text("Inside note", encoding="utf-8")
    outside.write_text("Outside note", encoding="utf-8")
    try:
        (folder / "inside-link.md").symlink_to(inside)
        (folder / "outside-link.md").symlink_to(outside)
        (folder / "chain.md").symlink_to(folder / "outside-link.md")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Cannot create file symlinks: {exc}")

    result = load_directory(str(folder))
    assert {doc["filename"]: doc["content"] for doc in result["documents"]} == {
        "inside.md": "Inside note",
        "inside-link.md": "Inside note",
    }
    assert {item["filename"]: item["reason"] for item in result["skipped"]} == {
        "outside-link.md": "Symlink points outside the selected folder",
        "chain.md": "Symlink points outside the selected folder",
    }
