/* Local photo data only; all captions are rendered as text, never HTML. */
(function (root) {
  'use strict';
  function normalizePhoto(photo) {
    if (!photo || typeof photo !== 'object' || !/^[a-zA-Z0-9_-]+$/.test(photo.id || '') ||
        typeof photo.src !== 'string' || !/^\/assets\/photos\/[a-zA-Z0-9_-]+\.(jpg|jpeg|png|webp)$/i.test(photo.src) ||
        !Number.isInteger(photo.width) || !Number.isInteger(photo.height) ||
        photo.width < 1 || photo.height < 1 || photo.width > 20000 || photo.height > 20000) return null;
    return { id: photo.id, src: photo.src, width: photo.width, height: photo.height,
      alt: typeof photo.alt === 'string' && photo.alt.trim() ? photo.alt.trim().slice(0, 500) : 'Photograph',
      location: typeof photo.location === 'string' ? photo.location.slice(0, 200) : '',
      year: typeof photo.year === 'string' || typeof photo.year === 'number' ? String(photo.year).slice(0, 10) : '',
      camera: typeof photo.camera === 'string' ? photo.camera.slice(0, 200) : '' };
  }
  function renderPhotos(doc, records) {
    const gallery = doc.getElementById('gallery');
    const status = doc.getElementById('gallery-status');
    gallery.replaceChildren();
    const photos = records.map(normalizePhoto).filter(Boolean);
    for (const photo of photos) {
      const figure = doc.createElement('figure');
      figure.className = 'photo';
      const link = doc.createElement('a');
      link.href = photo.src;
      const image = doc.createElement('img');
      image.src = photo.src;
      image.alt = photo.alt;
      image.width = photo.width;
      image.height = photo.height;
      image.loading = 'lazy';
      image.decoding = 'async';
      link.append(image);
      figure.append(link);
      if (photo.camera) {
        const camera = doc.createElement('span');
        camera.className = 'camera';
        camera.textContent = photo.camera;
        link.append(camera);
      }
      if (photo.location || photo.year) {
        const caption = doc.createElement('figcaption');
        caption.textContent = [photo.location, photo.year].filter(Boolean).join(', ');
        figure.append(caption);
      }
      gallery.append(figure);
    }
    status.textContent = photos.length ? '' : 'No photos yet.';
    status.hidden = photos.length > 0;
  }
  async function loadGallery(doc, fetcher) {
    const status = doc.getElementById('gallery-status');
    status.textContent = 'Loading photos…';
    try {
      const response = await fetcher('/photos/photos.json', { cache: 'no-cache' });
      if (!response.ok) throw new Error('Photo list unavailable');
      const records = await response.json();
      if (!Array.isArray(records)) throw new Error('Invalid photo list');
      renderPhotos(doc, records);
    } catch (error) {
      status.hidden = false;
      status.textContent = 'The photos couldn’t load. Please try again later.';
    }
  }
  /* The transform that places an image sitting at `to` exactly over the box `from`. */
  function transformBetween(from, to) {
    return `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`;
  }
  /* Enlarges a clicked photo from its place in the gallery to the centre of the screen, and back. */
  function setupViewer(doc, win) {
    const viewer = doc.createElement('dialog');
    viewer.className = 'photo-viewer';
    viewer.setAttribute('aria-label', 'Enlarged photo');
    const button = doc.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-label', 'Close photo');
    const large = doc.createElement('img');
    button.append(large);
    viewer.append(button);
    doc.body.append(viewer);
    let thumb = null;
    let closing = false;
    function animate(from, to, shadeFrom, shadeTo) {
      const still = win.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const timing = { duration: still ? 0 : 450, easing: 'cubic-bezier(.4, 0, .2, 1)', fill: 'both' };
      viewer.animate({ backgroundColor: [shadeFrom, shadeTo] }, timing);
      return large.animate({ transform: [from, to] }, timing);
    }
    function stopAnimations() {
      for (const item of [viewer, large]) for (const animation of item.getAnimations()) animation.cancel();
    }
    const clear = 'rgba(0, 0, 0, 0)';
    const shade = 'rgba(0, 0, 0, .88)';
    async function open(image) {
      if (thumb) return;
      thumb = image;
      closing = false;
      large.src = image.currentSrc || image.src;
      large.alt = image.alt;
      large.width = image.getAttribute('width');
      large.height = image.getAttribute('height');
      /* The enlarged copy has no size to animate until it is decoded. */
      try { await large.decode(); } catch (error) { win.location.href = image.src; return; }
      viewer.showModal();
      stopAnimations();
      animate(transformBetween(thumb.getBoundingClientRect(), large.getBoundingClientRect()), 'none', clear, shade);
      thumb.parentElement.style.visibility = 'hidden';
    }
    function close() {
      if (closing) return;
      closing = true;
      const shown = large.getBoundingClientRect();
      const shadeNow = win.getComputedStyle(viewer).backgroundColor;
      stopAnimations();
      const rest = large.getBoundingClientRect();
      animate(transformBetween(shown, rest), transformBetween(thumb.getBoundingClientRect(), rest), shadeNow, clear)
        .finished.then(() => viewer.close(), () => {});
    }
    button.addEventListener('click', close);
    viewer.addEventListener('cancel', event => { event.preventDefault(); close(); });
    viewer.addEventListener('close', () => { if (thumb) thumb.parentElement.style.visibility = ''; thumb = null; });
    doc.getElementById('gallery').addEventListener('click', event => {
      const link = event.target.closest('.photo a');
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const image = link.querySelector('img');
      if (!image.complete || !image.naturalWidth) return;
      event.preventDefault();
      open(image);
    });
  }
  const api = { normalizePhoto, renderPhotos, loadGallery, transformBetween };
  if (typeof module !== 'undefined') module.exports = api;
  root.PhotoGallery = api;
  if (typeof document !== 'undefined' && document.getElementById('gallery')) {
    loadGallery(document, root.fetch.bind(root));
    if (typeof HTMLDialogElement !== 'undefined') setupViewer(document, root);
  }
})(typeof window !== 'undefined' ? window : globalThis);
