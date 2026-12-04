"""A small in-memory inverted index with TF-IDF ranking."""

import math
import re
from collections import Counter, defaultdict
from difflib import get_close_matches


TOKEN_PATTERN = re.compile(r"\b\w+\b")
STOP_WORDS = {
    "a", "an", "the", "is", "am", "are", "was", "were", "of", "in", "on",
    "at", "to", "and", "or", "for", "with", "it", "this", "that", "what",
    "how", "do", "does", "did", "be", "been", "being", "as", "by", "from",
}


def searchable_terms(tokens: list[str]) -> list[str]:
    return [word for word in tokens if word not in STOP_WORDS]


class SearchEngine:
    def __init__(self, documents: list[dict]):
        self.documents = {document["filename"]: document["content"] for document in documents}
        # token -> filename -> {tf: int, positions: [int, ...]}
        self.inverted_index: dict[str, dict[str, dict]] = defaultdict(dict)
        for filename, content in self.documents.items():
            for position, token in enumerate(TOKEN_PATTERN.findall(content.lower())):
                posting = self.inverted_index[token].setdefault(
                    filename, {"tf": 0, "positions": []}
                )
                posting["tf"] += 1
                posting["positions"].append(position)

    def suggest_query(self, query: str):
        """Offer a close indexed spelling while keeping the rest of the query intact."""
        def correct_word(match):
            original = match.group()
            word = original.lower()
            if word in STOP_WORDS or word in self.inverted_index:
                return original
            if len(word) < 4 or not word.isalpha():
                return original
            vocabulary = (term for term in self.inverted_index if term not in STOP_WORDS)
            # A swapped pair in "pyhton" scores about 0.83 against "python".
            matches = get_close_matches(word, vocabulary, n=1, cutoff=0.83)
            return matches[0] if matches else original

        # Replace only word tokens so punctuation and spacing stay as typed.
        suggestion = TOKEN_PATTERN.sub(correct_word, query)
        return suggestion if suggestion != query else None

    def search(self, query: str) -> dict:
        """Return ranked matches and the status of the query."""
        query_terms = TOKEN_PATTERN.findall((query or "").lower())
        if not query_terms:
            return {"results": [], "status": "empty_query"}

        # Keep the full query for phrase checks and use filtered words for scoring.
        terms = searchable_terms(query_terms)
        if not terms:
            return {"results": [], "status": "stop_words_only"}

        document_count = len(self.documents)
        scores = defaultdict(float)
        term_frequencies = defaultdict(dict)
        for term, query_frequency in Counter(terms).items():
            postings = self.inverted_index.get(term, {})
            document_frequency = len(postings)
            idf = math.log((document_count + 1) / (document_frequency + 1)) + 1.0
            for filename, posting in postings.items():
                scores[filename] += posting["tf"] * idf * query_frequency
                term_frequencies[filename][term] = posting["tf"]

        # A phrase is a consecutive run of query tokens. This also recognizes
        # phrases separated by punctuation in a note, as allowed by the spec.
        results = []
        for filename, score in scores.items():
            phrase_matched = len(query_terms) > 1 and self._contains_phrase(filename, query_terms)
            multiplier = 2.0 if phrase_matched else 1.0
            frequencies = term_frequencies[filename]
            results.append({
                "filename": filename,
                "score": score * multiplier,
                "match_count": sum(frequencies.values()),
                "explanation": {
                    "term_frequencies": frequencies,
                    "distinct_terms": len(frequencies),
                    "phrase_boosted": phrase_matched,
                    "phrase_multiplier": multiplier,
                },
            })
        results.sort(
            key=lambda result: (-result["score"], result["filename"].casefold(), result["filename"])
        )
        return {"results": results, "status": "ok" if results else "no_matches"}

    def _contains_phrase(self, filename: str, terms: list[str]) -> bool:
        first_posting = self.inverted_index.get(terms[0], {}).get(filename)
        if first_posting is None:
            return False

        starts = set(first_posting["positions"])
        for offset, term in enumerate(terms[1:], start=1):
            posting = self.inverted_index.get(term, {}).get(filename)
            if posting is None:
                return False
            starts.intersection_update(position - offset for position in posting["positions"])
            if not starts:
                return False
        return True
