# bengrierson.com

A static GitHub Pages website. Public gallery: <https://bengrierson.com/photos/>.

## Add books

Edit `books/index.html` and add one `<li>` per book, following the example comment in that file. Then commit and push with Git; the photo manager publishes only photos.

## Add photos yourself

1. In this local website folder, double-click **Manage Photos.command**. Keep the Terminal window open; the browser opens the local manager at <http://127.0.0.1:8773/>.
2. Drag photos into the box, or choose files. Add optional location, year, camera and image description. Details apply to the selected batch; use separate batches for different captions.
3. Click **Add selected photos**, then review the local gallery. Nothing is uploaded to GitHub yet.
4. Click **Publish to GitHub** and confirm. This commits and pushes only `assets/photos/` and `photos/photos.json` to `origin main`. A successful push is **not** confirmation of deployment: allow GitHub Pages a few minutes, then open the public gallery.

You can also send photos and captions to Hermes and ask it to add and publish them.

### Privacy and limits

- JPEG, PNG and WebP only; up to 30 MB and 40 megapixels per photo. The manager rotates using EXIF orientation, resizes to a maximum edge of 2,000 pixels, and writes a new RGB JPEG at quality 85. GPS, EXIF and other original metadata are stripped. The original source file is untouched.
- **Images and captions become public**, including in this public repository and its history. Removing a gallery entry keeps the image file; previously published files remain accessible. Removal is not private-data erasure. Never publish sensitive images or captions.
- Drafts persist on this computer in the manifest and image folder. The local gallery includes both drafts and previously published images. A batch that fails partway keeps successful photos and reports how many; remaining selections can be retried.
- The manager binds only to `127.0.0.1`, requires same-origin browser mutations, and does not serve arbitrary repository files. Trusted local processes still have access. Stop it with **Control-C** in Terminal.

### Requirements and troubleshooting

- macOS with `/usr/bin/python3`, **Pillow**, Git, and an authenticated GitHub account allowed to push. GitHub CLI (`gh`) is recommended for initial login: `gh auth login`, then `gh auth setup-git`. The manager itself uses Git, not tokens or browser credentials.
- Test Pillow with `/usr/bin/python3 -c 'from PIL import Image, ImageOps'`. If missing, run `/usr/bin/python3 -m pip install --user Pillow`. If Python is missing, run `xcode-select --install` first.
- The checkout must be on `main`, and both fetch and push origin must be exactly `https://github.com/B3NGU1/bengrierson.com.git`. Unstage unrelated files before publishing. Unpushed non-photo commits must be published separately. Unstaged non-photo edits are left alone.
- If a push fails, fix authentication/network in Terminal and retry **Publish**. An already-created photo commit can be pushed on retry. With no changes or pending photo commits, Publish is a no-op. No force-push or automatic merge is performed; resolve remote conflicts with Git/Hermes.
- If the port is busy, stop the other manager. For manual startup: `/usr/bin/python3 tools/photo_manager.py --port 8774` (add `--no-browser` if desired).

### Tests

```sh
/usr/bin/python3 -m unittest discover -s tests -p 'test_photo_manager.py' -v
node --test tests/gallery.test.cjs tests/books.test.cjs
```
