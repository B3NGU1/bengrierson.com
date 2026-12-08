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
      if (photo.location || photo.year || photo.camera) {
        const caption = doc.createElement('figcaption');
        if (photo.location || photo.year) {
          const place = doc.createElement('span');
          place.textContent = [photo.location, photo.year].filter(Boolean).join(', ');
          caption.append(place);
        }
        if (photo.camera) {
          const camera = doc.createElement('span');
          camera.className = 'camera';
          camera.textContent = photo.camera;
          caption.append(camera);
        }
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
  const api = { normalizePhoto, renderPhotos, loadGallery };
  if (typeof module !== 'undefined') module.exports = api;
  root.PhotoGallery = api;
  if (typeof document !== 'undefined' && document.getElementById('gallery')) loadGallery(document, root.fetch.bind(root));
})(typeof window !== 'undefined' ? window : globalThis);
