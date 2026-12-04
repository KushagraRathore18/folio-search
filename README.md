# Folio — Mini Search Engine

[Open the live demo](https://folio-search.onrender.com/)

Folio v1.3.0 searches local notes and text-based PDFs. When you remember a phrase but forget the filename, enter what you remember to see ranked excerpts, open the full note, and find out why it matched.

![Folio homepage](docs/homepage.jpg)

## Install and run

Extract the ZIP and open a terminal in the folder containing `app.py`. You need Python 3.9 or newer with venv and pip. Local mode was tested with Python 3.9.6 and 3.12.14. Installation needs access to the packages or a local package cache. Once installed, Folio searches locally.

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

## Online demo

Set `FOLIO_DEMO_MODE=1` to run the hosted version. Visitors begin with the eight bundled teaching notes. Use **Add notes** to upload UTF-8 TXT, Markdown, or a text-based PDF, then search the new collection. In **Settings**, switch between **Sample notes** and **My uploaded notes**, or use **Clear my notes** to remove your uploads immediately. Hosted folder paths are unavailable. Keep sensitive documents in local mode.

The browser sends a signed cookie with a random visitor key. Flask verifies the cookie and uses the key to find that visitor’s collection in memory. The cookie contains no documents. Search and document requests use only the collection selected in that browser session. Tabs in the same browser profile share the same session. The server rejects writes from a different website origin.

Online notes expire after **20 minutes of inactivity**, when you clear them, or when the server restarts. Expired collections are removed on the next request that checks the index. The hosted server retains extracted text and its index in memory. It does not keep an uploaded original in a persistent folder. Limits are **2 MiB per file**, **4 files and 5 MiB per request**, and **6 notes, 200,000 characters, and 32,000 word tokens per collection**. PDFs have a **50-page** and **120,000 extracted-character** limit. The server allows up to **8 active upload sessions** and a **3-second pause between uploads** per session. A full server can still serve sample searches.

For local use, leave the variable unset or set it to `0`. Local uploads stay on disk under `uploaded_notes/`, and local Settings accepts a folder path. For a hosted preview on macOS or Linux, use `FOLIO_DEMO_MODE=1 python -m flask --app app run --port 5001` on loopback. In PowerShell, set `$env:FOLIO_DEMO_MODE = "1"` before starting Flask. Restart the server after changing modes.

## Publish to GitHub

Use the original Git checkout to retain its history. After approving publication, create an empty GitHub repository with your chosen visibility. Leave the GitHub initialization options for README, license and gitignore unchecked. From the checkout, run these commands with your own GitHub owner and repository name. [GitHub's guide to publishing an existing repository](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github)

```sh
git status --short
git remote add origin https://github.com/OWNER/REPOSITORY.git
git remote -v
git push -u origin main
```

## Deploy the demo to Render

After approving deployment, choose **New → Blueprint** in Render, connect the GitHub repository, and select `main`. Render reads `render.yaml` from the repository root. Review the **folio-search** web service before applying the Blueprint. The configuration uses a free instance and manual deploys after initial setup. [Render Blueprints guide](https://render.com/docs/infrastructure-as-code)

For a manual Web Service, use the Python runtime and the same settings:

| Setting | Value |
| --- | --- |
| Build command | `python -m pip install -r requirements-render.txt` |
| Start command | `gunicorn --workers 1 --no-control-socket --access-logfile /dev/null --bind "0.0.0.0:$PORT" app:app` |
| Environment | `FOLIO_DEMO_MODE=1`, `PYTHON_VERSION=3.12.14`, and a random `FOLIO_SESSION_SECRET` (the Blueprint generates it) |
| Health check | `/` |
| Auto-deploy | Off |

Gunicorn runs Flask with one worker so each visitor’s requests reach the same in-memory collection. Render supplies `PORT`. After the service starts, open its URL and confirm it shows **Online demo**, then search for `Python search engine` and open a result. Use demo mode for a public instance. [Render Flask deployment guide](https://render.com/docs/deploy-flask) · [Render web service ports](https://render.com/docs/web-services)

## Try it

- Search for `python` or `PYTHON`. Matching ignores capitalization. Try `Python search engine` and expand **Why this result?** under the first two notes.
- Type `Python serch engine` and click the spelling suggestion. Live searches keep the original input until you choose a correction.
- Open a result to read the highlighted note. **Copy text** copies the original text for TXT or Markdown, and the extracted text for PDFs. Esc closes the reader.
- Press / or Ctrl+K (⌘K on Mac) to focus search. Use the arrow keys to select a result and Enter to open it. An empty focused field shows up to five distinct submitted queries. History and the light/dark theme are stored in this browser.
- Open **Settings** to select a folder, re-index after editing files, or see skipped filenames and reasons. Relative paths start at the project directory. The interface also works in a single column on narrow screens.

![Search results with the ranking explanation open](docs/ranking.jpg)

## Find within a document

Open a result to jump to its first highlighted term. The reader toolbar shows the original search and the current match number. The active match is amber. Use **↑** and **↓** to move between matches, with wraparound at either end.

Press **Ctrl+F** or **⌘F** inside the reader to select its Find field. Press **Enter** for the next match, **Shift+Enter** for the previous match, and **Esc** to close the reader. Use **×** in the toolbar to clear all reader highlights.

The initial highlights follow the main search's meaningful terms. Editing the Find field looks for the exact letters and punctuation you type, ignoring case. You can search common words or parts of words without changing the main search. Find works on displayed TXT, Markdown and extracted PDF text. In Markdown a phrase can span inline formatting within a block. In extracted PDFs some lines may be split where the original layout placed a break.

## Add your own notes

Choose **+ Add notes**, browse or drop one or more files, review the list, and select **Add & index**. Success switches the active collection to **My uploaded notes**. Search immediately, or keep typing in an existing search. Additional uploads append to the collection. An identical filename is skipped with a reason. Rename the new file if you want both copies. A batch can contain both successful and rejected files.

![Choosing files to add](docs/upload.jpg)

The three files in `demo_notes/` are ready to upload. Search for `hygrometer` in the TXT, `spectroscope` in the Markdown, or `diffraction grating` on page two of the PDF. In **Settings**, use **Sample notes**, **My uploaded notes**, or enter a custom folder and click **Re-index**. On startup the sample notes are active. Choose **My uploaded notes** to reopen saved uploads.

### What the upload code does

1. The HTML file input lets the user select multiple files. The picker and drop area both pass files to the same JavaScript function. Removing a selection only changes that list.
2. JavaScript places the files into a `FormData` object, a browser container for form fields and binary files. A single request sends it to `POST /api/upload`. Flask provides those files in `request.files`.
3. Python checks the name, extension, size and contents. It accepts plain filenames, including spaces and Unicode, and rejects paths and reserved names. Opening an accepted file in exclusive binary creation mode (`xb`) saves the original bytes and prevents replacing an existing name.
4. For PDFs, `PdfReader` reads the pages. A loop calls `extract_text()` on each page and joins nonempty pages with a blank line. The reader highlights this extracted text and can copy it. Columns, tables, and line breaks depend on how the PDF was authored.
5. Folio keeps the originals under `uploaded_notes/` beside the application. It loads the existing collection, adds the validated documents, and builds the usual dictionary index with a fresh revision. Files supply persistence and the dictionary supplies fast lookups, so a database is unnecessary.

**Limits.** Upload up to 10 files, 10 MiB each, with a 32 MiB cap on the entire multipart request including form overhead. PDFs in uploads or custom folders also have a 200-page and 1,000,000-character extraction limit. Parser limits can reject unusually complex PDFs. TXT and Markdown uploads must contain nonempty UTF-8 text. Password-protected PDFs, scans without text, Word, PowerPoint and images are unsupported. OCR recognizes letters in pictures. Folio instead reads text already embedded in the PDF.

## How a search works

1. **Load the folder.** Python reads text from immediate regular files. It extracts text from .pdf files and decodes other folder files as UTF-8. Empty files, whitespace-only files, decoding failures and unreadable entries appear in Settings. Links that resolve outside the folder are skipped.
2. **Build an inverted index.** Think of an index at the back of a book. A dictionary maps each lowercase word to the files containing it. For each file, it stores a count and a list of word positions. For example, in “Python helps Python”, the positions of `python` are 0 and 2. Letters, digits and underscores form word tokens.
3. **Choose candidates.** Folio keeps the original query and filters its words using a small English stop-word set. Any remaining word can retrieve a document. For `the search engine`, only `search` and `engine` contribute to the base score. A query such as `the and of` prompts you to enter a more specific topic.
4. **Rank candidates with TF-IDF.** For each distinct scoring word, multiply its frequency in the document by its frequency in the query and its rarity in the collection. The rarity weight is `1 + ln((N + 1) / (df + 1))`, where `N` counts indexed documents and `df` counts documents containing the word. Add the contributions. Repetition and rarer terms can raise a score.
5. **Check the phrase.** For a multi-word query, the stored positions tell us whether every original word occurs in consecutive order, including stop words. If so, double the score once. Punctuation can occur between word tokens. Sort by descending score, then by filename for ties. **Why this result?** displays the actual counts, multiplier and final score rounded to two decimals.
6. **Show context.** The snippet prefers the complete phrase, then the first matching scoring word. The server escapes document text before inserting highlight tags. The reader renders the complete text with basic Markdown formatting for .md files.
7. **Suggest a spelling.** For an unknown alphabetic word at least four letters long, Python’s built-in difflib looks for a close indexed word with a similarity cutoff of 0.83. Stop words are excluded. Clicking a suggestion starts a new search.

Re-indexing builds a replacement in memory and gives it a new revision ID. A reader request carries the revision from its search. If another tab changes the index, Folio offers to refresh the results. An invalid folder leaves the current index available.

![Find Within Document showing the active highlight, match count and navigation controls](docs/reader.jpg)

## Project structure and stack

Python handles retrieval, Flask serves HTML and JSON, and the browser uses HTML, CSS and plain JavaScript. pytest runs the automated checks.

```text
app.py                  Flask routes, upload validation and storage, collection switching
engine.py               Word index, counts, positions, scoring, explanations and suggestions
loader.py               Folder validation, UTF-8 reading, PDF extraction and skipped reasons
snippets.py             Context selection, escaping and highlighting
setup_demo_data.py       Recreate the sample collection and error fixtures
benchmark.py            Generate temporary notes and time real engine operations
requirements.txt        Tested Flask, pypdf and pytest versions
requirements-render.txt  Hosted dependencies including Gunicorn
render.yaml             Read-only Render deployment settings
templates/index.html    Page structure, controls and dialogs
static/style.css        Themes, layout and typography
static/workspace.js     Live search, reader, keyboard controls, history and settings
sample_notes/           Eight demonstration notes and four edge-case fixtures
demo_notes/             Three educational upload fixtures, including a two-page PDF
tests/test_upload.py    Upload, PDF, persistence and validation checks
tests/test_demo_mode.py  Hosted restrictions, sample isolation and local controls
tests/test_search.py    Engine, loader, snippet and Flask API regression tests
docs/                   Homepage, ranking and reader screenshots
DEMO.md                 Short live demonstration checklist
README.md               Setup, implementation and release measurements
```

## Verification and performance

Run `python -m pytest -v` and `python benchmark.py` with the project environment active. On Windows you can use `.\.venv\Scripts\python.exe` in place of `python`. The v1.3.0 build passed **66 tests with 0 failures** on macOS. It covers hosted PDF uploads, visitor isolation, collection switching, expiration, resource limits and local behavior. The browser checks used a real PDF upload and verified search, automatic scrolling, match navigation, rapid typing and exact clipboard text. See `docs/optimization.md` for the verification details.

Three benchmark runs used Python 3.9.6 on macOS 27.0.1 (arm64, Apple M5, 16 GB). Each temporary note contained 120 tokens. Each run timed four queries 100 times per collection and verified the matching filenames and the expected phrase boost. The table gives the median of the three measured index times and the median of the three per-run average query times.

| Indexed documents | Index construction | Average query | Expected results |
| ---: | ---: | ---: | --- |
| 100 | 3.539 ms | 0.027 ms | Passed in all runs |
| 500 | 15.206 ms | 0.151 ms | Passed in all runs |
| 1,000 | 30.385 ms | 0.298 ms | Passed in all runs |

Separately, one run loaded the three educational files, including PDF extraction, in 5.06 ms and built their index in 0.055 ms. Page complexity affects extraction time.

The table reports in-memory timings on short synthetic notes. Generating files, reading them from disk, spelling suggestions, snippets, HTTP requests and browser rendering fall outside the timers. Real folders and machines will give different times.

## Scope and limitations

- Uploads accept .txt, .md and text-based .pdf. For other formats, export the text first. Markdown support includes headings, lists, emphasis, code, quotes and ordinary web links.
- Search uses exact word tokens. Word forms and synonyms can produce different results. Spelling suggestions depend on the vocabulary in the selected folder. Raw term counts can favor longer notes.
- The active index lives in memory, covers one folder level and is shared by the tabs using this server. Re-index after file changes. Restarting returns to the sample folder. Run the development server locally.
- On POSIX systems, local indexing of the sample folder normally finds eight notes and skips four entries. Windows normally indexes the permission fixture too, giving nine indexed and three skipped. The release was exercised on macOS. Windows and Linux commands are provided for those platforms.

## Development attribution

OpenAI Codex assisted with implementation, testing, and documentation for this student project. Folio's search uses a deterministic inverted index and TF-IDF ranking.
