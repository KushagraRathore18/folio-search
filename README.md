# Folio — Mini Search Engine

Folio searches a folder of local notes. When you remember a phrase but forget the filename, enter what you remember to see ranked excerpts, open the full note, and find out why it matched.

![Folio homepage](docs/homepage.jpg)

## Install and run

Extract the ZIP and open a terminal in the folder containing `app.py`. You need Python 3.9 or newer with venv and pip. The release was tested with Python 3.9.6. Installation needs access to the packages or a local package cache. Once installed, Folio searches locally.

**macOS and Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_demo_data.py
python -m flask --app app run --port 5001
```

**Windows PowerShell** — these commands use the virtual environment directly.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_demo_data.py
.\.venv\Scripts\python.exe -m flask --app app run --port 5001
```

Open [Folio on port 5001](http://127.0.0.1:5001/). Stop the server with Ctrl+C. You can also run `python app.py` on the default port 5000. The setup script recreates the named sample files, so keep your own notes in a separate folder. On macOS and Linux it restores the intentional permission error even when an extractor resets file permissions.

## Try it

- Search for `python` or `PYTHON`. Matching ignores capitalization. Try `Python search engine` and expand **Why this result?** under the first two notes.
- Type `Python serch engine` and click the spelling suggestion. Live searches keep the original input until you choose a correction.
- Open a result to read the highlighted note. **Copy text** copies the original file text, including Markdown. Esc closes the reader.
- Press / or Ctrl+K (⌘K on Mac) to focus search. Use the arrow keys to select a result and Enter to open it. An empty focused field shows up to five distinct submitted queries. History and the light/dark theme are stored in this browser.
- Open **Settings** to select a folder, re-index after editing files, or see skipped filenames and reasons. Relative paths start at the project directory. The interface also works in a single column on narrow screens.

![Search results with the ranking explanation open](docs/ranking.jpg)

## How a search works

1. **Load the folder.** Python reads immediate regular files as UTF-8 text. Plain text and Markdown notes work best. Empty files, whitespace-only files, decoding failures and unreadable entries appear in Settings. Links that resolve outside the folder are skipped.
2. **Build an inverted index.** Think of an index at the back of a book. A dictionary maps each lowercase word to the files containing it. For each file, it stores a count and a list of word positions. For example, in “Python helps Python”, the positions of `python` are 0 and 2. Letters, digits and underscores form word tokens.
3. **Choose candidates.** Folio keeps the original query and filters its words using a small English stop-word set. Any remaining word can retrieve a document. For `the search engine`, only `search` and `engine` contribute to the base score. A query such as `the and of` prompts you to enter a more specific topic.
4. **Rank candidates with TF-IDF.** For each distinct scoring word, multiply its frequency in the document by its frequency in the query and its rarity in the collection. The rarity weight is `1 + ln((N + 1) / (df + 1))`, where `N` counts indexed documents and `df` counts documents containing the word. Add the contributions. Repetition and rarer terms can raise a score.
5. **Check the phrase.** For a multi-word query, the stored positions tell us whether every original word occurs in consecutive order, including stop words. If so, double the score once. Punctuation can occur between word tokens. Sort by descending score, then by filename for ties. **Why this result?** displays the actual counts, multiplier and final score rounded to two decimals.
6. **Show context.** The snippet prefers the complete phrase, then the first matching scoring word. The server escapes document text before inserting highlight tags. The reader renders the complete text with basic Markdown formatting for .md files.
7. **Suggest a spelling.** For an unknown alphabetic word at least four letters long, Python’s built-in difflib looks for a close indexed word with a similarity cutoff of 0.83. Stop words are excluded. Clicking a suggestion starts a new search.

Re-indexing builds a replacement in memory and gives it a new revision ID. A reader request carries the revision from its search. If another tab changes the index, Folio offers to refresh the results. An invalid folder leaves the current index available.

![Full Markdown note with highlighted words](docs/reader.jpg)

## Project structure and stack

Python handles retrieval, Flask serves HTML and JSON, and the browser uses HTML, CSS and plain JavaScript. pytest runs the automated checks.

```text
app.py                  Flask routes for the page, indexing, search and document retrieval
engine.py               Word index, counts, positions, scoring, explanations and suggestions
loader.py               Folder validation, UTF-8 reading and skipped-file reasons
snippets.py             Context selection, escaping and highlighting
setup_demo_data.py       Recreate the sample collection and error fixtures
benchmark.py            Generate temporary notes and time real engine operations
requirements.txt        Tested Flask and pytest versions
templates/index.html    Page structure, controls and dialogs
static/style.css        Themes, layout and typography
static/workspace.js     Live search, reader, keyboard controls, history and settings
sample_notes/           Eight demonstration notes and four edge-case fixtures
tests/test_search.py    Engine, loader, snippet and Flask API regression tests
docs/                   Homepage, ranking and reader screenshots
DEMO.md                 Short live demonstration checklist
README.md               Setup, implementation and release measurements
```

## Verification and performance

Run `python -m pytest -v` and `python benchmark.py` with the project environment active. On Windows you can use `.\.venv\Scripts\python.exe` in place of `python`. The release suite passed **27 tests with 0 failures** on macOS. Browser checks covered the reader, raw-text copy, case-insensitive keyword search, rankings, spelling, history, stale results, settings, themes and narrow-screen layout.

Three benchmark runs used Python 3.9.6 on macOS 27.0.1 (arm64, Apple M5, 16 GB). Each temporary note contained 120 tokens. Each run timed four queries 100 times per collection and verified the matching filenames and the expected phrase boost. The table gives the median of the three measured index times and the median of the three per-run average query times.

| Indexed documents | Index construction | Average query | Expected results |
| ---: | ---: | ---: | --- |
| 100 | 3.030 ms | 0.027 ms | Passed in all runs |
| 500 | 15.113 ms | 0.142 ms | Passed in all runs |
| 1,000 | 30.847 ms | 0.277 ms | Passed in all runs |

These are in-memory timings on short synthetic notes. Generating files, reading them from disk, spelling suggestions, snippets, HTTP requests and browser rendering fall outside the timers. Real folders and machines will give different times.

## Scope and limitations

- The loader attempts UTF-8 decoding regardless of extension. PDF and Word files need conversion to plain text. Markdown support includes headings, lists, emphasis, code, quotes and ordinary web links.
- Search uses exact word tokens. Word forms and synonyms can produce different results. Spelling suggestions depend on the vocabulary in the selected folder. Raw term counts can favor longer notes.
- The active index lives in memory, covers one folder level and is shared by the tabs using this server. Re-index after file changes. Restarting returns to the sample folder. Run the development server locally.
- On POSIX systems, the demo normally indexes eight notes and skips four entries. Windows normally indexes the permission fixture too, giving nine indexed and three skipped. The release was exercised on macOS. Windows and Linux commands are provided for those platforms.
