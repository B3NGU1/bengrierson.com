/* Switches the book list between list and bookshelf views, remembers the choice, and turns books to show their spines. */
(function (root) {
  'use strict';
  const KEY = 'books-view';
  function setupBooks(doc, getStorage) {
    const books = doc.getElementById('books');
    const control = doc.getElementById('view-switch');
    const buttons = Array.from(control.querySelectorAll('button'));
    function show(view) {
      books.classList.toggle('shelf', view === 'shelf');
      for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.view === view));
    }
    let saved = null;
    try { saved = getStorage().getItem(KEY); } catch (error) { /* Storage may be blocked. */ }
    show(saved === 'shelf' ? 'shelf' : 'list');
    for (const button of buttons) button.addEventListener('click', () => {
      show(button.dataset.view);
      try { getStorage().setItem(KEY, button.dataset.view); } catch (error) { /* The switch still works. */ }
    });
    for (const book of books.querySelectorAll('.book')) book.addEventListener('click', () => {
      book.setAttribute('aria-pressed', String(book.getAttribute('aria-pressed') !== 'true'));
    });
    control.hidden = false;
  }
  if (typeof module !== 'undefined') module.exports = { setupBooks };
  if (typeof document !== 'undefined' && document.getElementById('books')) setupBooks(document, () => root.localStorage);
})(typeof window !== 'undefined' ? window : globalThis);
