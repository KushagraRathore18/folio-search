"""Create a small, intentionally imperfect note collection for the demo."""

from __future__ import annotations

import os
from pathlib import Path


DEMO_NOTES = {
    "01_python_basics.txt": """Python programming notes

Python is a readable programming language used for scripts, web applications, and data analysis. Python functions, lists, dictionaries, and modules make small programs easy to organize. A Python tutorial often starts with loops and functions. Python code can also connect to databases and build a search engine.
""",
    "02_search_algorithms.md": """# Search algorithms

A search engine finds useful documents by building an inverted index. Search algorithms tokenize text, count term frequency, and rank results with TF-IDF. An inverted index maps a word to the documents that contain it. Search engine ranking can boost an exact phrase match. Search algorithms also appear in pathfinding, where breadth-first search explores a graph layer by layer.
""",
    "03_machine_learning.txt": """Machine learning field notes

Machine learning systems learn patterns from examples. In Python, machine learning experiments often use numerical arrays, training data, and validation sets. A model can classify text, estimate a score, or recommend a document. Good machine learning practice includes checking data quality and measuring errors.
""",
    "04_neural_networks.md": """# Neural networks

Neural networks are machine learning models made of connected layers. During training, a neural network adjusts weights with gradient descent. Deep neural networks can recognize images or process language. Python is commonly used to prototype neural networks, but careful evaluation matters more than model size.
""",
    "05_databases.txt": """Database design notes

A database stores records so applications can retrieve and update them. Database indexes speed up lookups. Relational databases use tables, keys, and SQL queries. A search engine may use a database for metadata while keeping a separate inverted index for full-text search.
""",
    "06_python_search.md": """# Python search engine prototype

This Python search engine indexes local text files. Python search engine code can split a query into words, count occurrences, and rank documents. The search engine returns snippets around matching words. Python makes the prototype easy to inspect, and Python tests keep ranking behavior clear.
""",
    "07_data_pipelines.txt": """Data pipeline checklist

A data pipeline loads files, validates text encoding, and records skipped inputs. Clean data helps machine learning and database search. A pipeline should report errors clearly so an operator can fix source files. UTF-8 is a useful default for portable notes.
""",
    "08_web_apps.md": """# Small web applications

A Flask web application can expose JSON endpoints and serve a simple HTML interface. Browser JavaScript sends a search query and renders result cards. Accessible controls, visible loading feedback, and safe text rendering make a prototype pleasant to use. A modal can show the full note after a result is selected.
""",
}


def create_demo_data(folder: Path | str | None = None) -> Path:
    target = Path(folder) if folder is not None else Path(__file__).resolve().parent / "sample_notes"
    target.mkdir(parents=True, exist_ok=True)
    for filename, content in DEMO_NOTES.items():
        (target / filename).write_text(content, encoding="utf-8")
    (target / "empty.txt").write_bytes(b"")
    (target / "whitespace_only.txt").write_text("   \n   \n", encoding="utf-8")
    (target / "corrupted_binary.txt").write_bytes(b"\x89PNG\r\n\x1a\n\xff\xfe\x00")

    locked = target / "locked_unreadable.txt"
    if locked.exists() and os.name == "posix":
        locked.chmod(0o644)
    locked.write_text("A private note that should not be indexed.\n", encoding="utf-8")
    if os.name == "posix":
        locked.chmod(0o000)
    return target


if __name__ == "__main__":
    print(f"Demo notes created in {create_demo_data()}")
