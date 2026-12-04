"""Measure Folio with small, temporary text collections."""

import platform
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from engine import SearchEngine, TOKEN_PATTERN
from loader import load_directory


TOPICS = ["search engine", "neural networks", "relational databases", "weather patterns"]
REPEATS = 100


def benchmark(size):
    expected = {"the search engine": set(), "relational": set(), "research": set(), "quasar": set()}

    with TemporaryDirectory() as folder:
        for number in range(size):
            topic = TOPICS[number % len(TOPICS)]
            filename = f"note_{number:04d}.txt"
            paragraph = (
                f"Research note {number} covers the {topic}. Students review examples, "
                "record observations, discuss results, and collect evidence for future lessons. "
            )
            (Path(folder) / filename).write_text(paragraph * 6, encoding="utf-8")
            expected["research"].add(filename)
            if topic == "search engine":
                expected["the search engine"].add(filename)
            if topic == "relational databases":
                expected["relational"].add(filename)

        documents = load_directory(folder)["documents"]

    # Time index construction separately from generating and loading files.
    started = perf_counter()
    engine = SearchEngine(documents)
    index_ms = (perf_counter() - started) * 1000
    assert len(engine.documents) == size

    elapsed = 0
    for query, filenames in expected.items():
        # Check the exact filenames before timing repeated in-memory searches.
        results = engine.search(query)["results"]
        assert {result["filename"] for result in results} == filenames, query
        if query == "the search engine":
            assert all(result["explanation"]["phrase_boosted"] for result in results)

        started = perf_counter()
        for _ in range(REPEATS):
            engine.search(query)
        elapsed += perf_counter() - started

    average_query_ms = elapsed * 1000 / (len(expected) * REPEATS)
    words_per_note = len(TOKEN_PATTERN.findall(documents[0]["content"]))
    print(f"{len(engine.documents):>5} {words_per_note:>13} {index_ms:>10.3f} {average_query_ms:>14.3f}    yes")


if __name__ == "__main__":
    print(f"Python {platform.python_version()} on {platform.platform()}")
    print(f"Four queries, {REPEATS} timed searches per query per collection.")
    print("Notes  Words per note   Index ms   Avg query ms    Expected results")
    for size in (100, 500, 1000):
        benchmark(size)
