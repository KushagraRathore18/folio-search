# Folio live demo

1. **Start.** Follow the installation commands in README.md. With the environment active, run `python -m flask --app app run --port 5001` and open http://127.0.0.1:5001/. Start with the sample folder.
2. **Find a keyword.** Enter `python`, then `PYTHON`. Both find the same notes. Point out one highlighted excerpt.
3. **Explain ranking.** Choose `Python search engine`. Expand **Why this result?** for `06_python_search.md`. In the eight-note collection, Python occurs five times, search four times and engine four times. The full phrase earns ×2 and the score is 38.59. Compare it with a lower result showing ×1. Scores depend on the active collection.
4. **Correct a typo.** Type `Python serch engine`. Show the original results, then click **Python search engine** in the suggestion to run the correction.
5. **Explain stop words.** Search `the search engine`. Only two terms score, while the original three-word phrase can still earn ×2. Enter `the and of` to show the more-specific-topic message.
6. **Read a note.** Search `machine learning`, press ↓ and Enter. Show the highlighted note, click **Copy text**, and press Esc. Clear the input to show recent submitted searches.
7. **Add and re-index.** In a new folder beside sample_notes named `demo-extra`, save a UTF-8 file named `garden.txt` containing “Saffron grows in the garden.” Set **Settings → Notes folder** to `./demo-extra` and click **Re-index**. Search `saffron`. Add a second text file containing “Saffron flowers”, re-index, and show both results.
8. **Show error handling and restore.** Try `./missing-demo-folder` in Settings. The error leaves the current index usable. Set the path back to `./sample_notes`, click **Re-index**, and expand **Skipped files** to show the reasons. Close Settings and clear the query.
