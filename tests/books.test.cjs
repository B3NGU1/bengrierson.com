const { test } = require('node:test');
const assert = require('node:assert/strict');
const { setupBooks } = require('../assets/books.js');

function fixture() {
  const button = view => ({ dataset: { view }, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(_, fn) { this.click = fn; } });
  const list = button('list'), shelf = button('shelf');
  const classes = new Set();
  const nodes = {
    books: { classList: { toggle: (name, on) => on ? classes.add(name) : classes.delete(name) } },
    'view-switch': { hidden: true, querySelectorAll: () => [list, shelf] }
  };
  return { list, shelf, classes, nodes, doc: { getElementById: id => nodes[id] } };
}
function memory(value = null) {
  return { value, getItem() { return this.value; }, setItem(_, v) { this.value = v; } };
}

test('books start as a list, switch to a shelf and remember the choice', () => {
  const f = fixture(), store = memory();
  setupBooks(f.doc, () => store);
  assert.equal(f.nodes['view-switch'].hidden, false);
  assert.equal(f.classes.has('shelf'), false);
  f.shelf.click();
  assert.equal(f.classes.has('shelf'), true);
  assert.equal(f.shelf.attrs['aria-pressed'], 'true');
  assert.equal(f.list.attrs['aria-pressed'], 'false');
  const next = fixture();
  setupBooks(next.doc, () => store);
  assert.equal(next.classes.has('shelf'), true);
  next.list.click();
  assert.equal(next.classes.has('shelf'), false);
  assert.equal(store.value, 'list');
});

test('the switch works when browser storage is blocked', () => {
  const f = fixture();
  setupBooks(f.doc, () => { throw Error('blocked'); });
  f.shelf.click();
  assert.equal(f.classes.has('shelf'), true);
});
