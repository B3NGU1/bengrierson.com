#!/usr/bin/env python3
"""Loopback-only photo preparation and explicit Git publication."""
import base64
import io
import json
import os
import re
import secrets
import tempfile
from PIL import Image, ImageOps
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
import subprocess

REMOTE = 'https://github.com/B3NGU1/bengrierson.com.git'
MAX_IMAGE_BYTES = 30 * 1024 * 1024
# Base64 expands 30 MiB to 40 MiB; leave room for JSON and captions.
MAX_REQUEST_BYTES = 41 * 1024 * 1024


def publish(root):
    def git(*args):
        env = os.environ.copy()
        env['GIT_TERMINAL_PROMPT'] = '0'
        output = subprocess.run(['git', *args], cwd=root, env=env, capture_output=True,
                                text=True, check=True, timeout=90).stdout
        return output if '-z' in args else output.strip()

    def photo_only(paths):
        return all(p == 'photos/photos.json' or p.startswith('assets/photos/')
                   for p in paths.split('\0') if p)

    if git('remote', 'get-url', 'origin') != REMOTE or git('remote', 'get-url', '--push', '--all', 'origin') != REMOTE:
        raise ValueError('Origin must be the configured bengrierson.com HTTPS repository.')
    if git('branch', '--show-current') != 'main':
        raise ValueError('Switch to main before publishing.')
    if not photo_only(git('diff', '--cached', '--name-only', '-z')):
        raise ValueError('Unstage unrelated files before publishing photos.')
    if not photo_only(git('log', '--format=', '--name-only', '-z', 'origin/main..HEAD')):
        raise ValueError('Unpushed non-photo commits exist. Publish those separately first.')
    (root / 'assets/photos').mkdir(parents=True, exist_ok=True)
    git('add', '--all', '--', 'assets/photos', 'photos/photos.json')
    staged = git('diff', '--cached', '--name-only', '-z')
    if not photo_only(staged):
        raise ValueError('Unrelated staged changes appeared; publication stopped.')
    if staged:
        git('commit', '-m', 'Update photo gallery')
    elif git('rev-list', '--count', 'origin/main..HEAD') == '0':
        return {'status': 'noop', 'message': 'No photo changes to publish.'}
    commit = git('rev-parse', 'HEAD')
    git('push', 'origin', 'main')
    remote = git('ls-remote', 'origin', 'refs/heads/main').split()
    if not remote or remote[0] != commit:
        raise ValueError('Push finished but remote verification failed. Check GitHub before retrying.')
    return {'status': 'pushed', 'commit': commit,
            'message': 'Pushed to GitHub. GitHub Pages deployment may take a few minutes; not yet verified live.'}


def create_server(root=None, port=8773):
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    lock = threading.RLock()
    manifest = root / 'photos/photos.json'

    def read_photos():
        return json.loads(manifest.read_text()) if manifest.exists() else []

    def write_photos(photos):
        manifest.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=manifest.parent, delete=False) as file:
                name = file.name
                json.dump(photos, file, ensure_ascii=False, indent=2)
                file.write('\n')
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, manifest)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    def upload(payload):
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), str):
            raise ValueError('Expected base64 image')
        for field, cap in [('alt', 500), ('location', 200), ('year', 20), ('camera', 200)]:
            value = payload.get(field, '')
            if not isinstance(value, str) or len(value) > cap or any(ord(c) < 32 or ord(c) == 127 for c in value):
                raise ValueError('Invalid metadata')
            payload[field] = value.strip()
        raw = base64.b64decode(payload['data'], validate=True)
        if len(raw) > MAX_IMAGE_BYTES:
            raise ValueError('Image exceeds 30 MB')
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in ('JPEG', 'PNG', 'WEBP'):
                raise ValueError('Use JPEG, PNG or WebP')
            if source.width * source.height > min(Image.MAX_IMAGE_PIXELS or 40_000_000, 40_000_000):
                raise ValueError('Image exceeds safe pixel limit')
            source.load()
            image = ImageOps.exif_transpose(source)
            image.thumbnail((2000, 2000), Image.Resampling.LANCZOS)
            fresh = Image.new('RGB', image.size, 'white')
            if image.mode in ('RGBA', 'LA') or 'transparency' in image.info:
                rgba = image.convert('RGBA')
                fresh.paste(rgba, mask=rgba.getchannel('A'))
            else:
                fresh.paste(image.convert('RGB'))
        ident = secrets.token_hex(16)
        directory = root / 'assets/photos'
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / (ident + '.jpg')
        record = dict(id=ident, src='/assets/photos/' + ident + '.jpg', width=fresh.width, height=fresh.height,
                      alt=payload.get('alt') or payload.get('location') or 'Photograph',
                      location=payload.get('location', ''), year=payload.get('year', ''), camera=payload.get('camera', ''))
        try:
            fresh.save(path, 'JPEG', quality=85)
            write_photos([record] + read_photos())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return record

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data, mime='application/json'):
            body = json.dumps(data).encode() if mime == 'application/json' else data
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)

        def valid_host(self):
            return self.headers.get('Host') == '127.0.0.1:' + str(self.server.server_port)

        def do_GET(self):
            if not self.valid_host():
                return self.reply(403, {'error': 'Invalid Host'})
            if self.path == '/':
                return self.reply(200, (root / 'tools/photo-manager.html').read_bytes(), 'text/html; charset=utf-8')
            if self.path == '/api/photos':
                with lock:
                    return self.reply(200, read_photos())
            if re.fullmatch(r'/assets/photos/[0-9a-f]{32}\.jpg', self.path):
                path = root / self.path.lstrip('/')
                if path.is_file() and not path.is_symlink():
                    return self.reply(200, path.read_bytes(), 'image/jpeg')
            return self.reply(404, {'error': 'Not found'})

        def do_POST(self):
            if not self.valid_host() or self.headers.get('Origin') != 'http://' + self.headers.get('Host', ''):
                self.close_connection = True
                return self.reply(403, {'error': 'Use the local manager page'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_REQUEST_BYTES or self.headers.get('Transfer-Encoding'):
                self.close_connection = True
                return self.reply(413, {'error': 'Request exceeds 41 MB or invalid length'})
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                self.close_connection = True
                return self.reply(415, {'error': 'Expected application/json'})
            if self.path not in ('/api/photos', '/api/delete', '/api/publish'):
                return self.reply(404, {'error': 'Not found'})
            try:
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError('Expected JSON object')
                with lock:
                    if self.path == '/api/publish':
                        try:
                            return self.reply(200, publish(root))
                        except ValueError as error:
                            return self.reply(409, {'error': str(error)})
                        except (subprocess.SubprocessError, OSError):
                            return self.reply(503, {'error': 'Git publication failed. Check network and GitHub authentication in Terminal. If a commit succeeded, retry Publish to push it; no credentials are shown here.'})
                    if self.path == '/api/delete':
                        ident = payload.get('id')
                        if not isinstance(ident, str) or not re.fullmatch(r'[0-9a-f]{32}', ident):
                            raise ValueError('Invalid photo identifier')
                        photos = read_photos()
                        remaining = [p for p in photos if p['id'] != ident]
                        if len(remaining) == len(photos):
                            return self.reply(404, {'error': 'Photo not found'})
                        write_photos(remaining)
                        return self.reply(200, {'status': 'removed', 'filesKept': True})
                    record = upload(payload)
                self.reply(201, record)
            except (ValueError, KeyError, TypeError, OSError, Image.DecompressionBombError):
                self.reply(400, {'error': 'Invalid image or metadata'})

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    import argparse
    import webbrowser
    parser = argparse.ArgumentParser(description='Local photo manager for bengrierson.com')
    parser.add_argument('--port', type=int, default=8773)
    parser.add_argument('--no-browser', action='store_true', help='Do not open the browser automatically')
    args = parser.parse_args()
    try:
        server = create_server(port=args.port)
    except OSError:
        parser.exit(1, 'Cannot start local server. Close the other photo manager or choose --port 8774.\n')
    url = 'http://127.0.0.1:' + str(server.server_port) + '/'
    print('Photo manager: ' + url + '\nKeep this Terminal open. Press Control-C to stop.', flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
