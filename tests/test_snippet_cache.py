"""Regression checks for reusing query patterns across document previews."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from snippets import generate_snippet


def test_reused_query_marks_each_document_independently():
    assert generate_snippet("Python & HTML", "python") == "<mark>Python</mark> &amp; HTML"
    assert generate_snippet("HTML and Python", "python") == "HTML and <mark>Python</mark>"


def test_switching_queries_does_not_reuse_the_wrong_pattern():
    text = "Python and HTML"
    assert generate_snippet(text, "python") == "<mark>Python</mark> and HTML"
    assert generate_snippet(text, "html") == "Python and <mark>HTML</mark>"
    assert generate_snippet(text, "the and") == text
    assert generate_snippet(text, "python") == "<mark>Python</mark> and HTML"
