const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const script = path.join(__dirname, '../assets/gallery.js');

test('photo records accept only local image paths and valid dimensions', () => {
  assert.ok(fs.existsSync(script), 'gallery implementation is missing');
  const { normalizePhoto } = require(script);
  const photo = { id: 'a1', src: '/assets/photos/a1.jpg', width: 1200, height: 800, location: 'Paris', year: '2026', camera: 'Sony', alt: 'A street' };
  assert.deepEqual(normalizePhoto(photo), photo);
  for (const change of [{src: 'https://other.example/x.jpg'}, {src:'javascript:alert(1)'}, {src:'/assets/photos/../x.jpg'}, {width:0}, {height:NaN}, {id:'../x'}]) {
    assert.equal(normalizePhoto({...photo,...change}), null);
  }
  assert.equal(normalizePhoto(null), null);
  assert.equal(normalizePhoto({}), null);
});

test('homepage links to the photo page, with a usable empty state and no-JS message', () => {
  const home = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
  assert.match(home, /href="\/photos\/"/);
  const gallery = path.join(__dirname, '../photos/index.html');
  assert.ok(fs.existsSync(gallery), 'photo page is missing');
  const html = fs.readFileSync(gallery, 'utf8');
  assert.match(html, /aria-current="page"/);
  assert.match(html, /id="gallery"/);
  assert.match(html, /No photos yet/);
  assert.match(html, /<noscript>/);
  assert.match(html, /\/assets\/gallery.js/);
  assert.ok(Array.isArray(JSON.parse(fs.readFileSync(path.join(__dirname, '../photos/photos.json'), 'utf8'))));
});

class Element {
  constructor(tag) { this.tagName = tag; this.children = []; this.textContent = ''; this.hidden = false; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
}
function documentFixture() {
  const nodes = { gallery: new Element('div'), 'gallery-status': new Element('p') };
  return { nodes, getElementById: id => nodes[id], createElement: tag => new Element(tag) };
}

test('gallery renders images with intrinsic size, lazy loading, safe text captions and original links', () => {
  const { renderPhotos } = require(script);
  assert.equal(typeof renderPhotos, 'function', 'gallery renderer is missing');
  const doc = documentFixture();
  renderPhotos(doc, [{ id:'x',src:'/assets/photos/x.jpg',width:600,height:900,alt:'Street',location:'<script>bad</script>',year:'2026',camera:'Sony' }, {src:'bad'}]);
  assert.equal(doc.nodes.gallery.children.length, 1);
  const figure = doc.nodes.gallery.children[0];
  const link = figure.children[0];
  assert.equal(link.href, '/assets/photos/x.jpg');
  const image = link.children[0];
  assert.equal(image.width, 600);
  assert.equal(image.height, 900);
  assert.equal(image.loading, 'lazy');
  assert.equal(image.alt, 'Street');
  assert.equal(figure.children[1].textContent, '<script>bad</script>, 2026');
  assert.equal(link.children[1].textContent, 'Sony');
  assert.equal(doc.nodes['gallery-status'].hidden, true);
});

test('empty gallery and loading failures give honest visible messages', async () => {
  const { renderPhotos, loadGallery } = require(script);
  assert.equal(typeof loadGallery, 'function', 'gallery loader is missing');
  const doc = documentFixture();
  renderPhotos(doc, []);
  assert.equal(doc.nodes['gallery-status'].textContent, 'No photos yet.');
  assert.equal(doc.nodes['gallery-status'].hidden, false);
  await loadGallery(doc, async () => { throw Error('offline'); });
  assert.match(doc.nodes['gallery-status'].textContent, /couldn’t load/i);
  await loadGallery(doc, async () => ({ok:true,json:async () => ({bad:true})}));
  assert.match(doc.nodes['gallery-status'].textContent, /couldn’t load/i);
  await loadGallery(doc, async () => ({ok:true,json:async () => []}));
  assert.equal(doc.nodes['gallery-status'].textContent, 'No photos yet.');
});

test('an enlarged photo starts exactly over its thumbnail', () => {
  const { transformBetween } = require(script);
  assert.equal(
    transformBetween({ left: 24, top: 300, width: 250, height: 150 }, { left: 100, top: 50, width: 1000, height: 600 }),
    'translate(-76px, 250px) scale(0.25, 0.25)');
});
