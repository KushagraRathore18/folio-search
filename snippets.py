"""Safe, query-aware HTML preview snippets."""

import html
import re


from engine import TOKEN_PATTERN, searchable_terms


def _inside_word(text: str, position: int) -> bool:
    if not 0 < position < len(text):
        return False
    before, after = text[position - 1], text[position]
    return (before.isalnum() or before == "_") and (after.isalnum() or after == "_")


def _snap_start(text: str, position: int) -> int:
    while _inside_word(text, position):
        position -= 1
    return position


def _snap_end(text: str, position: int) -> int:
    while _inside_word(text, position):
        position += 1
    return position


def generate_snippet(
    raw_text: str, query: str, window_before: int = 80, window_after: int = 120
) -> str:
    """Return escaped HTML with only query words or the phrase marked."""
    query_terms = TOKEN_PATTERN.findall((query or "").lower())
    terms = [re.escape(term) for term in searchable_terms(query_terms)]
    patterns = []
    first_match = None
    # A full phrase can include stop words. Standalone highlights use scoring words.
    if terms and len(query_terms) > 1:
        phrase = r"\b" + r"\W+".join(re.escape(term) for term in query_terms) + r"\b"
        first_match = re.search(phrase, raw_text, re.IGNORECASE)
        patterns.append(phrase)

    if terms:
        patterns.append(r"\b(?:" + "|".join(dict.fromkeys(terms)) + r")\b")
    highlights = re.compile("|".join(patterns), re.IGNORECASE) if patterns else None
    if first_match is None and highlights:
        first_match = highlights.search(raw_text)

    if first_match:
        start = _snap_start(raw_text, max(0, first_match.start() - max(0, window_before)))
        end = _snap_end(raw_text, min(len(raw_text), first_match.end() + max(0, window_after)))
    else:
        start = 0
        end = _snap_end(raw_text, min(len(raw_text), max(1, window_before + window_after)))

    excerpt = raw_text[start:end]
    # Pick spans in plain text, then escape every fragment before adding markup.
    fragments = []
    cursor = 0
    for match in highlights.finditer(excerpt) if highlights else ():
        fragments.append((html.escape(excerpt[cursor:match.start()]), False))
        fragments.append((html.escape(match.group()), True))
        cursor = match.end()
    fragments.append((html.escape(excerpt[cursor:]), False))
    parts = [f"<mark>{value}</mark>" if marked else value for value, marked in fragments]
    return ("..." if start else "") + "".join(parts) + ("..." if end < len(raw_text) else "")
