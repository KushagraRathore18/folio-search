const byId = (id) => document.getElementById(id);
const queryInput = byId('search-query');
const resultList = byId('result-list');
const documentContent = byId('document-content');
const copyButton = byId('copy-button');
const reader = byId('reader-dialog');
const indexDialog = byId('index-dialog');
const initialIndex = JSON.parse(byId('initial-index').textContent);
const online = initialIndex.collection !== undefined;
const state = {rawContent: null, indexedCount: initialIndex.indexed_count};
let searchTimer;
let searchRequest;
let pendingQuery;
let loadingTimer;
let readerRequest;
let copyTimer;
const recentSearchesKey = 'folio-recent-searches';
let recentSearches = readRecentSearches();

function readRecentSearches() {
  try {
    const saved = JSON.parse(localStorage.getItem(recentSearchesKey));
    if (Array.isArray(saved)) return saved.filter((query) => typeof query === 'string').slice(0, 5);
  } catch {
    // Search still works when storage is blocked or contains invalid data.
  }
  return [];
}

function showRecentSearches() {
  byId('recent-searches').hidden = Boolean(queryInput.value) || recentSearches.length === 0;
  const list = byId('recent-list');
  list.replaceChildren();
  for (const query of recentSearches) {
    const item = element('li');
    const button = element('button', 'recent-query', query);
    button.type = 'button';
    button.addEventListener('click', () => submitSearch(query));
    item.append(button);
    list.append(item);
  }
}

function submitSearch(value) {
  const query = value.trim();
  if (query) {
    // Move a repeated query to the front and keep only the five newest.
    recentSearches = recentSearches.filter((previous) => previous.toLowerCase() !== query.toLowerCase());
    recentSearches.unshift(query);
    recentSearches = recentSearches.slice(0, 5);
    try { localStorage.setItem(recentSearchesKey, JSON.stringify(recentSearches)); } catch {}
  }
  queryInput.value = query;
  queryInput.focus();
  showRecentSearches();
  updateHero();
  runSearch();
}

byId('clear-history').addEventListener('click', () => {
  recentSearches = [];
  try { localStorage.removeItem(recentSearchesKey); } catch {}
  queryInput.focus();
  showRecentSearches();
});

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function icon(name, className) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'icon ' + className);
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', '#icon-' + name);
  svg.append(use);
  return svg;
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const toggle = byId('theme-toggle');
  const dark = theme === 'dark';
  byId('theme-symbol').setAttribute('href', dark ? '#icon-sun' : '#icon-moon');
  toggle.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
}

setTheme(document.documentElement.dataset.theme);
if (/Mac|iPhone|iPad/.test(navigator.platform)) byId('search-key').textContent = '⌘ K';
byId('theme-toggle').addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  setTheme(theme);
  try { localStorage.setItem('folio-theme', theme); } catch {}
});

function renderIndex({indexed_count, skipped, folder_path, elapsed_ms, collection}) {
  state.indexedCount = indexed_count;
  const count = indexed_count + (indexed_count === 1 ? ' document indexed' : ' documents indexed');
  byId('index-summary').textContent = count;
  byId('index-dot').classList.toggle('is-ready', indexed_count > 0);
  byId('empty-index').hidden = indexed_count > 0;
  byId('settings-count').textContent = count;
  if (online) {
    byId('settings-folder').textContent = collection === 'uploads' ? 'My uploaded notes' : 'Sample notes';
    for (const button of document.querySelectorAll('[data-collection]')) {
      button.setAttribute('aria-pressed', String(button.dataset.collection === collection));
    }
    return;
  }
  byId('index-folder').textContent = folder_path;
  byId('settings-folder').textContent = folder_path;
  byId('skipped-heading').textContent = 'Skipped files (' + skipped.length + ')';
  byId('index-time').textContent = elapsed_ms === undefined ? '' : 'Index updated.';
  const items = skipped.map(({filename, reason}) => {
    const item = element('li');
    item.append(element('span', 'mono', filename), element('span', 'muted', reason));
    return item;
  });
  byId('skipped-list').replaceChildren(...(items.length ? items : [element('li', 'muted', 'No files were skipped.')]));
}

async function getJson(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Could not connect to Folio. Check that Flask is running and try again.');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const error = new Error(data?.error || 'The server could not complete the request. Try again.');
    error.status = response.status;
    throw error;
  }
  return data;
}

function fileType(filename) {
  return /\.[^.]+$/.exec(filename.toLowerCase())?.[0] || '';
}

function updateHero() {
  const hasText = queryInput.value.length > 0;
  const hasQuery = queryInput.value.trim().length > 0;
  byId('workspace').classList.toggle('has-query', hasQuery);
  byId('clear-button').hidden = !hasText;
  byId('recent-searches').hidden = hasText || recentSearches.length === 0;
}

function setFeedback(message, detail = '') {
  const feedback = byId('search-feedback');
  feedback.classList.toggle('is-message', Boolean(detail));
  if (detail) feedback.replaceChildren(element('strong', '', message), element('p', '', detail));
  else feedback.textContent = message;
}

function resultExplanation(result) {
  const details = element('details', 'result-explanation');
  const summary = element('summary', '', 'Why this result?');
  const info = result.explanation;
  const words = [];
  for (const [term, count] of Object.entries(info.term_frequencies)) {
    words.push(term + ' × ' + count);
  }
  const label = info.distinct_terms === 1 ? 'distinct query word' : 'distinct query words';
  const phrase = info.phrase_boosted ? 'Exact phrase boost applied' : 'No exact phrase boost';
  details.append(summary,
    element('p', '', info.distinct_terms + ' ' + label + ' matched: ' + words.join(', ')),
    element('p', '', phrase + ' (×' + info.phrase_multiplier + '). Final relevance score: ' + result.score.toFixed(2) + '.')
  );
  return details;
}

function showResults(results, query, message, revision, detail) {
  const focusedCard = resultList.contains(document.activeElement);
  const items = results.map((result, index) => {
    const item = element('li');
    const row = element('button', 'result-row');
    row.type = 'button';
    if (index !== 0) row.tabIndex = -1;
    const rank = element('span', 'result-rank', String(index + 1).padStart(2, '0'));
    rank.setAttribute('aria-hidden', 'true');
    const type = fileType(result.filename);
    const heading = element('strong', 'filename');
    if (type && result.filename.length > type.length) {
      heading.append(result.filename.slice(0, -type.length), element('span', 'file-type', result.filename.slice(-type.length)));
    } else {
      heading.textContent = result.filename;
    }
    const snippet = element('span', 'snippet');
    // The API escapes file contents and inserts only mark elements.
    snippet.innerHTML = result.snippet;
    // Hide a leading Markdown heading marker without touching the highlight elements.
    const firstPart = snippet.firstChild;
    if (type === '.md' && firstPart?.nodeType === Node.TEXT_NODE) {
      firstPart.textContent = firstPart.textContent.replace(/^#{1,6}[ \t]+/, '');
    }
    const main = element('span', 'result-main');
    main.append(heading, snippet);
    const meta = element('span', 'result-meta');
    const score = element('span', 'result-score', result.score.toFixed(2));
    score.prepend(element('span', 'score-label', 'Relevance '));
    meta.append(score, icon('arrow', 'result-arrow'));
    row.append(rank, main, meta);
    row.addEventListener('click', () => {
      if (queryInput.value === query) {
        const matchedTerms = Object.keys(result.explanation.term_frequencies);
        openNote(result.filename, matchedTerms, revision, query);
      }
    });
    item.append(row, resultExplanation(result));
    return item;
  });
  resultList.replaceChildren(...items);
  resultList.hidden = !items.length;
  setFeedback(message, detail);
  updateHero();
  if (focusedCard && !document.querySelector('dialog[open]')) (resultList.querySelector('button') || queryInput).focus();
}

function cancelSearch() {
  byId('spelling-hint').hidden = true;
  clearTimeout(searchTimer);
  clearTimeout(loadingTimer);
  searchRequest?.abort();
  searchRequest = null;
  resultList.removeAttribute('aria-busy');
}

async function runSearch() {
  const query = queryInput.value;
  if (searchRequest && pendingQuery === query) return;
  cancelSearch();
  if (!query.trim()) {
    showResults([], '', '');
    return;
  }
  const controller = new AbortController();
  searchRequest = controller;
  pendingQuery = query;
  resultList.setAttribute('aria-busy', 'true');
  loadingTimer = setTimeout(() => setFeedback('Searching…'), 180);
  try {
    const data = await getJson('/api/search?q=' + encodeURIComponent(query), {signal: controller.signal});
    if (controller.signal.aborted) return;
    if (online) renderIndex(data.index);
    const feedback = {
      empty_query: ['Enter a word or phrase to search.', 'Include at least one letter or number.'],
      stop_words_only: ['Try searching for a more specific word or topic.'],
      no_matches: state.indexedCount === 0
        ? ['No documents indexed.', online ? 'Add notes or switch to Sample notes.' : 'Choose a folder in Settings to get started.']
        : ['No matching documents.', data.suggestion ? '' : 'Try a different word or check your spelling.'],
      ok: [data.count + (data.count === 1 ? ' matching document' : ' matching documents')],
    }[data.status];
    showResults(data.results, data.query, feedback[0], data.revision, feedback[1]);
    if (data.suggestion) {
      byId('corrected-query').textContent = data.suggestion;
      byId('spelling-hint').hidden = false;
    }
  } catch (error) {
    if (!controller.signal.aborted) showResults([], query, 'Search unavailable.', undefined, error.message);
  } finally {
    if (searchRequest === controller) {
      clearTimeout(loadingTimer);
      searchRequest = null;
      resultList.removeAttribute('aria-busy');
    }
  }
}

function queueSearch() {
  cancelSearch();
  updateHero();
  if (queryInput.value.trim()) searchTimer = setTimeout(runSearch, 120);
  else showResults([], '', '');
}

queryInput.addEventListener('input', (event) => {
  if (event.isComposing) cancelSearch();
  else queueSearch();
});
queryInput.addEventListener('compositionend', queueSearch);
byId('search-form').addEventListener('submit', (event) => {
  event.preventDefault();
  submitSearch(queryInput.value);
});
byId('clear-button').addEventListener('click', () => {
  queryInput.value = '';
  queueSearch();
  queryInput.focus();
});
byId('corrected-query').addEventListener('click', (event) => submitSearch(event.currentTarget.textContent));
byId('query-suggestions').addEventListener('click', (event) => {
  const prompt = event.target.closest('button[data-query]');
  if (!prompt) return;
  submitSearch(prompt.dataset.query);
});

document.addEventListener('keydown', (event) => {
  if (document.querySelector('dialog[open]') || event.isComposing || event.defaultPrevented) return;
  if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    queryInput.focus();
    return;
  }
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  const editable = event.target.closest('input, textarea, select, [contenteditable]');
  if (event.key === '/' && !editable) {
    event.preventDefault();
    queryInput.focus();
    return;
  }
  if (!['ArrowDown', 'ArrowUp'].includes(event.key) || (editable && event.target !== queryInput)) return;
  const cards = [...resultList.querySelectorAll('.result-row')];
  if (!cards.length) return;
  event.preventDefault();
  const current = cards.indexOf(document.activeElement.closest('li')?.querySelector('.result-row'));
  const next = current < 0 ? 0 : Math.max(0, Math.min(cards.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)));
  cards.forEach((card, index) => { card.tabIndex = index === next ? 0 : -1; });
  cards[next].focus();
});

for (const dialog of document.querySelectorAll('dialog')) {
  dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
  let pressedOutside = false;
  const outside = (event) => {
    const rect = dialog.getBoundingClientRect();
    return event.target === dialog &&
      (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom);
  };
  dialog.addEventListener('pointerdown', (event) => { pressedOutside = outside(event); });
  dialog.addEventListener('click', (event) => {
    if (pressedOutside && outside(event)) dialog.close();
    pressedOutside = false;
  });
}
byId('index-toggle')?.addEventListener('click', () => indexDialog.showModal());
byId('help-toggle').addEventListener('click', () => helpDialog.showModal());
byId('index-form')?.addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = byId('index-button');
  if (button.disabled) return;
  const input = byId('folder-path');
  const folderPath = input.value;
  button.disabled = true;
  input.readOnly = true;
  button.textContent = 'Indexing…';
  byId('index-time').textContent = 'Reading documents…';
  byId('index-error').hidden = true;
  try {
    const data = await getJson('/api/index', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({folder_path: folderPath}),
    });
    switchCollection(data);
  } catch (error) {
    byId('index-time').textContent = '';
    const alert = byId('index-error');
    alert.textContent = error.message;
    alert.hidden = false;
  } finally {
    button.disabled = false;
    input.readOnly = false;
    button.textContent = 'Re-index';
  }
});

function resetCopy() {
  clearTimeout(copyTimer);
  byId('copy-label').textContent = 'Copy text';
  byId('copy-feedback').textContent = '';
  copyButton.disabled = state.rawContent === null;
}

function showReaderMessage(title, description, stale = false) {
  documentContent.hidden = true;
  documentContent.replaceChildren();
  byId('reader-empty').hidden = false;
  byId('reader-empty-title').textContent = title;
  byId('reader-empty-description').textContent = description;
  byId('refresh-results').hidden = !stale;
}

byId('refresh-results').addEventListener('click', async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    // The homepage carries the active folder and counts after another tab re-indexes.
    const response = await fetch('/', {cache: 'no-store'});
    if (response.ok) {
      const page = new DOMParser().parseFromString(await response.text(), 'text/html');
      const current = JSON.parse(page.getElementById('initial-index').textContent);
      renderIndex(current);
      if (!online) byId('folder-path').value = current.folder_path;
    }
  } catch {
    // Search reports connection failures in the main view.
  } finally {
    button.disabled = false;
    if (reader.open && !button.hidden) {
      reader.close();
      queryInput.focus();
    }
    runSearch();
  }
});

const readerQuery = byId('reader-query');
const readerScroll = byId('reader-scroll');
let readerMatches = [];
let activeMatch = -1;
let readerFindTimer;

function showReaderMatch(index) {
  for (const mark of readerMatches[activeMatch] || []) mark.classList.remove('active-match');
  const count = readerMatches.length;
  activeMatch = count ? (index + count) % count : -1;
  byId('reader-match-count').textContent = count ? (activeMatch + 1) + ' of ' + count
    : readerQuery.value ? 'No matches' : '';
  byId('reader-prev').disabled = count === 0;
  byId('reader-next').disabled = count === 0;
  byId('reader-clear').hidden = readerQuery.value === '';
  if (!count) return;
  for (const mark of readerMatches[activeMatch]) mark.classList.add('active-match');
  const first = readerMatches[activeMatch][0];
  // Move only the drawer's scrolling area, with some context above the match.
  readerScroll.scrollTop += first.getBoundingClientRect().top
    - readerScroll.getBoundingClientRect().top - readerScroll.clientHeight / 4;
}

function findInReader() {
  clearTimeout(readerFindTimer);
  readerFindTimer = undefined;
  for (const mark of documentContent.querySelectorAll('mark')) mark.replaceWith(...mark.childNodes);
  documentContent.normalize();
  readerMatches = [];
  activeMatch = -1;
  const query = readerQuery.value;
  if (query) {
    // Escape punctuation so the user's query is treated as ordinary text.
    const literal = query.replace(/[.*+?^\x24{}()|[\]\\]/g, '\\$&');
    const pattern = new RegExp(literal, 'giu');
    for (const block of documentContent.querySelectorAll('.plain-text, h3, h4, h5, h6, p, li, pre, blockquote')) {
      highlightReaderBlock(block, pattern);
    }
  }
  showReaderMatch(0);
}

function highlightReaderBlock(block, pattern) {
  const hits = [...block.textContent.matchAll(pattern)];
  if (!hits.length) return;

  // A phrase can span inline Markdown. All of its highlighted pieces count as one match.
  const groups = hits.map(() => []);
  const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  let offset = 0;
  let hitIndex = 0;
  for (const node of nodes) {
    const text = node.data;
    const end = offset + text.length;
    // Skip empty or unmatched text nodes without allocating DOM fragments.
    if (!text.length || hitIndex >= hits.length || hits[hitIndex].index >= end) {
      offset = end;
      continue;
    }
    const parts = document.createDocumentFragment();
    let cursor = 0;
    while (hitIndex < hits.length && hits[hitIndex].index < end) {
      const hit = hits[hitIndex];
      const hitEnd = hit.index + hit[0].length;
      const start = Math.max(0, hit.index - offset);
      const stop = Math.min(text.length, hitEnd - offset);
      const mark = element('mark', '', text.slice(start, stop));
      parts.append(text.slice(cursor, start), mark);
      groups[hitIndex].push(mark);
      cursor = stop;
      if (hitEnd > end) break;
      hitIndex++;
    }
    if (parts.childNodes.length) {
      parts.append(text.slice(cursor));
      node.replaceWith(parts);
    }
    offset = end;
  }
  for (const group of groups) readerMatches.push(group);
}

function queueReaderFind(event) {
  clearTimeout(readerFindTimer);
  readerFindTimer = undefined;
  // Wait for a short pause in typing before rebuilding the document highlights.
  if (!event.isComposing) readerFindTimer = setTimeout(findInReader, 120);
}

function navigateReaderMatch(direction) {
  // Navigation must use the latest query, even during the debounce delay.
  if (readerFindTimer !== undefined) findInReader();
  showReaderMatch(activeMatch + direction);
}

readerQuery.addEventListener('input', queueReaderFind);
readerQuery.addEventListener('compositionend', queueReaderFind);
byId('reader-prev').addEventListener('click', () => navigateReaderMatch(-1));
byId('reader-next').addEventListener('click', () => navigateReaderMatch(1));
byId('reader-clear').addEventListener('click', () => {
  readerQuery.value = '';
  findInReader();
  readerQuery.focus();
});
reader.addEventListener('keydown', event => {
  if (byId('reader-find').hidden || event.isComposing) return;
  if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'f') {
    event.preventDefault();
    readerQuery.focus();
    readerQuery.select();
  } else if (event.target === readerQuery && event.key === 'Enter') {
    event.preventDefault();
    navigateReaderMatch(event.shiftKey ? -1 : 1);
  }
});

reader.addEventListener('close', () => {
  if (reader.open) return;
  clearTimeout(readerFindTimer);
  readerFindTimer = undefined;
  readerMatches = [];
  activeMatch = -1;
  documentContent.replaceChildren();
  readerRequest?.abort();
  state.rawContent = null;
  resetCopy();
});

async function openNote(filename, matchedTerms, revision, query) {
  clearTimeout(readerFindTimer);
  readerFindTimer = undefined;
  readerRequest?.abort();
  const controller = new AbortController();
  readerRequest = controller;
  state.rawContent = null;
  resetCopy();
  byId('reader-find').hidden = true;
  readerMatches = [];
  activeMatch = -1;
  byId('reader-file').textContent = filename;
  const type = fileType(filename);
  byId('reader-type').textContent = type === '.pdf' ? '.pdf · Extracted PDF text' : type;
  byId('reader-type').hidden = !type;
  showReaderMessage('Opening document…', '');
  if (!reader.open) reader.showModal();
  byId('reader-scroll').scrollTop = 0;
  try {
    const params = new URLSearchParams({name: filename, revision});
    const {content} = await getJson('/api/document?' + params, {signal: controller.signal});
    if (controller.signal.aborted || !reader.open) return;
    paintDocument(content, filename, matchedTerms);
    readerQuery.value = query;
    byId('reader-find').hidden = false;
    // The original marks reflect the main search's meaningful terms.
    readerMatches = [...documentContent.querySelectorAll('mark')].map(mark => [mark]);
    showReaderMatch(0);
    state.rawContent = content;
    resetCopy();
  } catch (error) {
    if (!controller.signal.aborted && reader.open) {
      if (error.status === 409) showReaderMessage('The index changed.', 'Refresh your results to open the current document.', true);
      else showReaderMessage('Could not open document.', error.message);
    }
  } finally {
    if (readerRequest === controller) readerRequest = null;
  }
}

copyButton.addEventListener('click', async () => {
  const raw = state.rawContent;
  if (raw === null) return;
  try {
    await navigator.clipboard.writeText(raw);
    if (state.rawContent !== raw) return;
    byId('copy-label').textContent = 'Copied';
    byId('copy-feedback').textContent = 'Document copied to clipboard.';
  } catch {
    if (state.rawContent !== raw) return;
    byId('copy-label').textContent = 'Copy unavailable';
    byId('copy-feedback').textContent = 'Clipboard access is unavailable. Select the text to copy it.';
  }
  clearTimeout(copyTimer);
  copyTimer = setTimeout(resetCopy, 2000);
});

// The reader builds DOM nodes from text. Note contents never become executable HTML.
const words = /[\p{L}\p{N}_]+/gu;

function appendHighlighted(parent, text, terms) {
  if (!text) return;
  if (!terms.size) {
    parent.append(text);
    return;
  }
  let start = 0;
  const chunks = document.createDocumentFragment();
  for (const match of text.matchAll(words)) {
    if (!terms.has(match[0].toLowerCase())) continue;
    if (match.index > start) chunks.append(text.slice(start, match.index));
    chunks.append(element('mark', '', match[0]));
    start = match.index + match[0].length;
  }
  if (start < text.length) chunks.append(text.slice(start));
  parent.append(chunks);
}

function appendInline(parent, text, terms) {
  const inline = /(\x60([^\x60]+)\x60|\*\*(.+?)\*\*|\*([^*]+)\*|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\))/g;
  let start = 0;
  for (const match of text.matchAll(inline)) {
    appendHighlighted(parent, text.slice(start, match.index), terms);
    const node = element(match[2] ? 'code' : match[3] ? 'strong' : match[4] ? 'em' : 'a');
    if (match[6]) {
      node.href = match[6];
      node.target = '_blank';
      node.rel = 'noopener noreferrer';
    }
    appendHighlighted(node, match[2] || match[3] || match[4] || match[5], terms);
    parent.append(node);
    start = match.index + match[0].length;
  }
  appendHighlighted(parent, text.slice(start), terms);
}

const listMarker = /^\s*(?:([-+*])|(\d+)[.)])\s+(.+)$/;
const headingMarker = /^\s*(#{1,6})\s+(.+)$/;
const fenceMarker = /^\s*(\x60{3,}|~{3,})/;
const quoteMarker = /^\s*>\s?/;
const ruleMarker = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;

function renderMarkdown(raw, terms) {
  const output = document.createDocumentFragment();
  const lines = raw.split(/\r\n?|\n/);
  let lineNumber = 0;

  function appendBlock(tag, text) {
    const block = element(tag);
    appendInline(block, text, terms);
    output.append(block);
  }

  while (lineNumber < lines.length) {
    const line = lines[lineNumber++];
    if (!line.trim()) continue;
    const fence = fenceMarker.exec(line);
    const heading = headingMarker.exec(line);
    const list = listMarker.exec(line);

    if (fence) {
      const code = element('code');
      const contents = [];
      const closingFence = new RegExp('^\\s*' + fence[1][0] + '{' + fence[1].length + ',}\\s*$');
      while (lineNumber < lines.length && !closingFence.test(lines[lineNumber])) {
        contents.push(lines[lineNumber++]);
      }
      if (lineNumber < lines.length) lineNumber++;
      appendHighlighted(code, contents.join('\n'), terms);
      const pre = element('pre');
      pre.append(code);
      output.append(pre);
    } else if (heading) {
      appendBlock('h' + Math.min(6, heading[1].length + 2), heading[2].replace(/\s+#+\s*$/, ''));
    } else if (ruleMarker.test(line)) {
      output.append(element('hr'));
    } else if (list) {
      const group = element(list[2] ? 'ol' : 'ul');
      if (list[2]) group.start = Number(list[2]);
      let item = list;
      do {
        const li = element('li');
        appendInline(li, item[3], terms);
        group.append(li);
        item = listMarker.exec(lines[lineNumber] || '');
        if (!item || Boolean(item[2]) !== Boolean(list[2])) break;
        lineNumber++;
      } while (true);
      output.append(group);
    } else if (quoteMarker.test(line)) {
      const quote = [line.replace(quoteMarker, '')];
      while (lineNumber < lines.length && quoteMarker.test(lines[lineNumber])) {
        quote.push(lines[lineNumber++].replace(quoteMarker, ''));
      }
      appendBlock('blockquote', quote.join(' '));
    } else {
      const paragraph = [line];
      while (lineNumber < lines.length && lines[lineNumber].trim()) {
        const next = lines[lineNumber];
        if ([listMarker, headingMarker, fenceMarker, quoteMarker, ruleMarker].some((pattern) => pattern.test(next))) break;
        paragraph.push(next);
        lineNumber++;
      }
      appendBlock('p', paragraph.join(' '));
    }
  }
  return output;
}

function paintDocument(raw, filename, matchedTerms) {
  const terms = new Set(matchedTerms);
  if (fileType(filename) === '.md') {
    documentContent.replaceChildren(renderMarkdown(raw, terms));
  } else {
    const plain = element('div', 'plain-text');
    appendHighlighted(plain, raw, terms);
    documentContent.replaceChildren(plain);
  }
  byId('reader-empty').hidden = true;
  documentContent.hidden = false;
}

renderIndex(initialIndex);
showRecentSearches();

function switchCollection(data) {
  cancelSearch();
  if (!online) byId('folder-path').value = data.folder_path;
  renderIndex(data);
  showResults([], '', '');
  if (queryInput.value.trim()) runSearch();
}

for (const button of document.querySelectorAll('[data-folder]')) {
  button.addEventListener('click', () => {
    if (byId('index-button').disabled) return;
    byId('folder-path').value = button.dataset.folder;
    byId('index-form').requestSubmit();
  });
}

const onlineButtons = document.querySelectorAll('[data-collection], #clear-online-notes');
for (const button of onlineButtons) {
  button.addEventListener('click', async () => {
    const clearNotes = button.id === 'clear-online-notes';
    const error = byId('index-error');
    const status = byId('index-time');
    error.hidden = true;
    status.textContent = '';
    for (const control of onlineButtons) control.disabled = true;
    try {
      const data = await getJson(clearNotes ? '/api/clear' : '/api/index', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(clearNotes ? {} : {collection: button.dataset.collection}),
      });
      switchCollection(data);
      status.textContent = clearNotes ? 'Your online notes were cleared.' : 'Collection switched.';
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    } finally {
      for (const control of onlineButtons) control.disabled = false;
    }
  });
}

const uploadDialog = byId('upload-dialog');
const fileInput = byId('note-files');
const dropArea = byId('drop-area');
let selectedNotes = [];
let uploading = false;

function renderSelection() {
  const list = byId('selected-notes');
  list.replaceChildren();
  for (const file of selectedNotes) {
    const item = element('li');
    const remove = element('button', 'text-button', 'Remove');
    remove.setAttribute('aria-label', 'Remove ' + file.name);
    remove.disabled = uploading;
    remove.addEventListener('click', () => {
      selectedNotes = selectedNotes.filter(note => note !== file);
      renderSelection();
      byId('browse-notes').focus();
    });
    item.append(element('span', '', file.name), remove);
    list.append(item);
  }
  byId('selected-count').textContent = selectedNotes.length + ' selected';
  byId('browse-notes').disabled = uploading;
  byId('upload-submit').disabled = uploading || !selectedNotes.length;
}

function selectFiles(files) {
  if (uploading) return;
  byId('upload-status').textContent = '';
  const report = byId('upload-report');
  report.replaceChildren();
  for (const file of files) {
    let reason = '';
    if (!/\.(txt|md|pdf)$/i.test(file.name)) reason = 'Choose TXT, Markdown or a text-based PDF.';
    else if (file.size > (online ? 2 : 10) * 1024 * 1024) reason = online ? 'File exceeds 2 MiB.' : 'File exceeds 10 MiB.';
    else if (selectedNotes.length >= (online ? 4 : 10)) reason = online ? 'Select at most 4 notes at once.' : 'Select at most 10 notes at once.';
    else if (selectedNotes.some(note => note.name === file.name)) reason = 'Already selected.';
    if (reason) report.append(element('li', '', file.name + ' — ' + reason));
    else selectedNotes.push(file);
  }
  renderSelection();
}

byId('add-notes')?.addEventListener('click', () => {
  if (!uploading && !selectedNotes.length) {
    byId('upload-status').textContent = '';
    byId('upload-report').replaceChildren();
  }
  renderSelection();
  uploadDialog.showModal();
});
byId('browse-notes')?.addEventListener('click', () => fileInput.click());
fileInput?.addEventListener('change', () => {
  selectFiles(fileInput.files);
  fileInput.value = '';
});
for (const eventName of ['dragover', 'drop']) {
  dropArea?.addEventListener(eventName, event => {
    event.preventDefault();
    if (eventName === 'drop') selectFiles(event.dataTransfer.files);
  });
}

byId('upload-submit')?.addEventListener('click', async () => {
  if (uploading || !selectedNotes.length) return;
  uploading = true;
  renderSelection();
  const status = byId('upload-status');
  const report = byId('upload-report');
  report.replaceChildren();
  status.textContent = 'Uploading and indexing…';
  try {
    const body = new FormData();
    for (const file of selectedNotes) body.append('files', file);
    const data = await getJson('/api/upload', {method: 'POST', body});
    for (const name of data.added) report.append(element('li', '', name + ' — Added'));
    for (const item of data.rejected) report.append(element('li', '', item.filename + ' — ' + item.reason));
    if (data.added.length) {
      switchCollection(data);
      status.textContent = data.added.length + ' added. Now searching My uploaded notes (' + data.indexed_count + ' indexed).';
    } else {
      status.textContent = 'No notes added. See the reasons below.';
    }
    selectedNotes = [];
  } catch (error) {
    status.textContent = error.message;
  } finally {
    uploading = false;
    renderSelection();
  }
});
