# Folio live demo

1. **Start.** Follow the installation commands in README.md. With the environment active, run `python -m flask --app app run --port 5001` and open http://127.0.0.1:5001/. Start with the sample folder.
2. **Find a keyword.** Enter `python`, then `PYTHON`. Both find the same notes. Point out one highlighted excerpt.
3. **Explain ranking.** Choose `Python search engine`. Expand **Why this result?** for `06_python_search.md`. In the eight-note collection, Python occurs five times, search four times and engine four times. The full phrase earns ×2 and the score is 38.59. Compare it with a lower result showing ×1. Scores depend on the active collection.
4. **Correct a typo.** Type `Python serch engine`. Show the original results, then click **Python search engine** in the suggestion to run the correction.
5. **Explain stop words.** Search `the search engine`. Only two terms score, while the original three-word phrase can still earn ×2. Enter `the and of` to show the more-specific-topic message.
6. **Read a note.** Search `machine learning`, press ↓ and Enter. Show the highlighted note, click **Copy text**, and press Esc. Clear the input to show recent submitted searches.
7. **Upload unseen notes.** Select **+ Add notes**. Browse or drop the three files in `demo_notes/` and choose **Add & index**. On a fresh installation, the status reports three additions. Use a new filename for repeat demonstrations because existing names are skipped.
8. **Search your own collection.** Try `hygrometer`, `spectroscope`, then `diffraction grating`. Expand **Why this result?** on the PDF and open the reader. The phrase is on page two. **Copy text** includes both pages.
   Try **Ctrl+F** or **⌘F**, type `spectrum`, and use Enter and Shift+Enter to move through the matches. Watch the counter wrap and the amber highlight move while the page behind the reader stays still.
9. **Show a rejected file.** Select `sample_notes/corrupted_binary.txt` and submit. Read the reason. Search for `parallax` to show the earlier upload is still available.
10. **Switch collections.** In Settings, choose **Sample notes** and then **My uploaded notes**. Uploaded originals survive a restart. End on **Sample notes** and clear the query.

**Viva question — how can a PDF use the same ranking code?** The loader gives the engine a filename and a text string for every document. Once pypdf has extracted the words, the engine can count and rank them exactly as it does for a text file. Image-only notes would require OCR to produce those words.
