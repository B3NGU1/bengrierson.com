import base64
import http.client
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('photo_manager', ROOT / 'tools/photo_manager.py')
manager = importlib.util.module_from_spec(SPEC)
if SPEC.origin and Path(SPEC.origin).exists():
    SPEC.loader.exec_module(manager)


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'tools').mkdir()
        (self.root / 'tools/photo-manager.html').write_text('<h1>Photo manager</h1>')
        (self.root / 'private.txt').write_text('private')
        self.addCleanup(self.temp.cleanup)
        self.assertTrue(hasattr(manager, 'create_server'), 'local server factory is missing')
        self.server = manager.create_server(root=self.root, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)
        self.host = '127.0.0.1:' + str(self.server.server_port)

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, payload=None, headers=None):
        body = json.dumps(payload).encode() if payload is not None else None
        defaults = {'Host': self.host, 'Origin': 'http://' + self.host, 'Content-Type': 'application/json'}
        defaults.update(headers or {})
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            try:
                conn.request(method, path, body=body, headers=defaults)
            except (BrokenPipeError, ConnectionResetError):
                # An early HTTP rejection may close while a large body is sending.
                pass
            response = conn.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            conn.close()

    def image_payload(self, size=(2400, 1200), fmt='JPEG'):
        image = Image.new('RGB', size, 'red')
        exif = Image.Exif()
        exif[274] = 6
        exif[271] = 'Private camera'
        output = io.BytesIO()
        image.save(output, format=fmt, exif=exif)
        return {'data': base64.b64encode(output.getvalue()).decode(), 'location': 'Paris', 'year': '2026', 'camera': 'Film'}

    def test_upload_sanitizes_and_persists_newest_first(self):
        first = self.request('POST', '/api/photos', self.image_payload())
        self.assertEqual(first[0], 201, first[1])
        record = json.loads(first[1])
        self.assertRegex(record['id'], r'^[0-9a-f]{32}$')
        self.assertEqual((record['width'], record['height']), (1000, 2000))
        self.assertEqual(record['alt'], 'Paris')
        image_path = self.root / record['src'].lstrip('/')
        with Image.open(image_path) as image:
            self.assertEqual(image.mode, 'RGB')
            self.assertFalse(image.getexif())
            self.assertNotIn('exif', image.info)
        self.assertEqual(self.request('GET', record['src'])[0], 200)
        second = json.loads(self.request('POST', '/api/photos', self.image_payload(fmt='PNG'))[1])
        persisted = json.loads((self.root / 'photos/photos.json').read_text())
        self.assertEqual([p['id'] for p in persisted], [second['id'], record['id']])
        self.assertEqual(json.loads(self.request('GET', '/api/photos')[1]), persisted)

    def test_mutations_require_origin_host_and_bounded_json(self):
        payload = self.image_payload(size=(20, 10))
        for headers in [{'Origin': 'http://evil.example'}, {'Origin': ''}, {'Host': 'evil.example'}]:
            self.assertEqual(self.request('POST', '/api/photos', payload, headers)[0], 403)
        self.assertEqual(self.request('POST', '/api/photos', {}, {'Content-Length': str(41 * 1024 * 1024 + 1)})[0], 413)
        self.assertEqual(self.request('POST', '/api/photos', payload, {'Content-Type': 'text/plain'})[0], 415)
        self.assertEqual(json.loads(self.request('GET', '/api/photos')[1]), [])

    def test_invalid_images_metadata_and_bombs_leave_no_files(self):
        for payload in [{'data': 'bad!'}, {'data': base64.b64encode(b'<svg/>').decode()},
                        {**self.image_payload(size=(10, 10)), 'alt': ['not text']},
                        {**self.image_payload(size=(10, 10)), 'location': 'x' * 201},
                        {**self.image_payload(size=(10, 10)), 'camera': 'a' + chr(0) + 'b'},
                        {'data': base64.b64encode(b'x' * (30 * 1024 * 1024 + 1)).decode()}]:
            self.assertEqual(self.request('POST', '/api/photos', payload)[0], 400)
        with patch.object(manager.Image, 'MAX_IMAGE_PIXELS', 20):
            self.assertEqual(self.request('POST', '/api/photos', self.image_payload(size=(10, 10)))[0], 400)
        self.assertEqual(json.loads(self.request('GET', '/api/photos')[1]), [])
        self.assertFalse(list(self.root.glob('assets/photos/*')))

    def test_accepts_images_up_to_30_mb_with_base64_overhead(self):
        payload = self.image_payload(size=(10, 10))
        raw = base64.b64decode(payload['data'])
        payload['data'] = base64.b64encode(raw + b'\0' * (30 * 1024 * 1024 - len(raw))).decode()
        status, body, _ = self.request('POST', '/api/photos', payload)
        self.assertEqual(status, 201, body)
        payload['data'] = base64.b64encode(raw + b'\0' * (30 * 1024 * 1024 + 1 - len(raw))).decode()
        self.assertEqual(self.request('POST', '/api/photos', payload)[0], 400)
        self.assertEqual(len(json.loads(self.request('GET', '/api/photos')[1])), 1)
        ui = (ROOT / 'tools/photo-manager.html').read_text()
        self.assertIn('up to 30 MB each', ui)
        self.assertIn('file.size > 30 * 1024 * 1024', ui)

    def test_delete_is_manifest_only_and_validates_identifier(self):
        record = json.loads(self.request('POST', '/api/photos', self.image_payload(size=(10, 10)))[1])
        self.assertEqual(self.request('POST', '/api/delete', {'id': '../private'})[0], 400)
        self.assertEqual(self.request('POST', '/api/delete', {'id': record['id']}, {'Origin': 'http://evil.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/delete', {'id': record['id']})[0], 200)
        self.assertEqual(json.loads((self.root / 'photos/photos.json').read_text()), [])
        self.assertTrue((self.root / record['src'].lstrip('/')).exists())
        self.assertEqual(self.request('POST', '/api/delete', {'id': record['id']})[0], 404)

    def test_failed_manifest_write_cleans_image(self):
        with patch.object(manager.os, 'replace', side_effect=OSError('disk failure')):
            self.assertEqual(self.request('POST', '/api/photos', self.image_payload(size=(10, 10)))[0], 400)
        self.assertFalse(list(self.root.glob('assets/photos/*')))
        self.assertFalse(list(self.root.glob('photos/*')))

    def git_stub(self, overrides=None):
        overrides = overrides or {}
        def run(args, **kwargs):
            command = tuple(args[1:])
            values = {
                ('remote', 'get-url', 'origin'): manager.REMOTE,
                ('remote', 'get-url', '--push', '--all', 'origin'): manager.REMOTE,
                ('branch', '--show-current'): 'main',
                ('diff', '--cached', '--name-only', '-z'): 'photos/photos.json' + chr(0),
                ('log', '--format=', '--name-only', '-z', 'origin/main..HEAD'): '',
                ('rev-list', '--count', 'origin/main..HEAD'): '0',
                ('rev-parse', 'HEAD'): 'abc123',
                ('ls-remote', 'origin', 'refs/heads/main'): 'abc123' + chr(9) + 'refs/heads/main',
            }
            return manager.subprocess.CompletedProcess(args, 0, overrides.get(command, values.get(command, '')), '')
        return run

    def test_publish_scopes_stage_commit_push_and_verifies_remote(self):
        self.assertTrue(hasattr(manager, 'REMOTE'), 'publisher is missing')
        with patch.object(manager.subprocess, 'run', side_effect=self.git_stub()) as run:
            status, body, _ = self.request('POST', '/api/publish', {})
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)['status'], 'pushed')
        commands = [c.args[0][1:] for c in run.call_args_list]
        self.assertIn(['add', '--all', '--', 'assets/photos', 'photos/photos.json'], commands)
        self.assertIn(['commit', '-m', 'Update photo gallery'], commands)
        self.assertIn(['push', 'origin', 'main'], commands)
        self.assertEqual(commands[-1], ['ls-remote', 'origin', 'refs/heads/main'])

    def test_publish_refuses_wrong_repository_branch_or_unrelated_staging(self):
        self.assertTrue(hasattr(manager, 'REMOTE'), 'publisher is missing')
        for overrides in [
            {('remote', 'get-url', 'origin'): 'https://evil.example/repo'},
            {('remote', 'get-url', '--push', '--all', 'origin'): 'ssh://other'},
            {('branch', '--show-current'): 'feature'},
            {('diff', '--cached', '--name-only', '-z'): 'index.html' + chr(0)},
            {('diff', '--cached', '--name-only', '-z'): ' photos/photos.json' + chr(0)},
            {('diff', '--cached', '--name-only', '-z'): '   ' + chr(0)},
            {('log', '--format=', '--name-only', '-z', 'origin/main..HEAD'): 'README.md' + chr(0)},
        ]:
            with patch.object(manager.subprocess, 'run', side_effect=self.git_stub(overrides)) as run:
                self.assertEqual(self.request('POST', '/api/publish', {})[0], 409)
            self.assertFalse(any(c.args[0][1] in ('add', 'commit', 'push') for c in run.call_args_list))

    def test_publish_no_changes_is_noop(self):
        self.assertTrue(hasattr(manager, 'REMOTE'), 'publisher is missing')
        with patch.object(manager.subprocess, 'run', side_effect=self.git_stub({('diff', '--cached', '--name-only', '-z'): ''})) as run:
            self.assertEqual(json.loads(self.request('POST', '/api/publish', {})[1])['status'], 'noop')
        self.assertFalse(any(c.args[0][1] in ('commit', 'push') for c in run.call_args_list))

    def test_publish_retries_pending_photo_commits(self):
        overrides = {('diff', '--cached', '--name-only', '-z'): '',
                     ('rev-list', '--count', 'origin/main..HEAD'): '1',
                     ('log', '--format=', '--name-only', '-z', 'origin/main..HEAD'): 'assets/photos/abc.jpg' + chr(0) + 'photos/photos.json' + chr(0)}
        with patch.object(manager.subprocess, 'run', side_effect=self.git_stub(overrides)) as run:
            status, body, _ = self.request('POST', '/api/publish', {})
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)['status'], 'pushed')
        self.assertFalse(any(c.args[0][1] == 'commit' for c in run.call_args_list))

    def test_publish_real_git_noop_with_empty_photo_directory(self):
        import subprocess
        def git(*args):
            return subprocess.run(['git', *args], cwd=self.root, capture_output=True, text=True, check=True)
        git('init', '-b', 'main')
        git('config', 'user.name', 'Local QA')
        git('config', 'user.email', 'local@example.invalid')
        git('remote', 'add', 'origin', manager.REMOTE)
        (self.root / 'photos').mkdir()
        (self.root / 'photos/photos.json').write_text('[]\n')
        git('add', 'photos/photos.json')
        git('commit', '-m', 'Initial fixture')
        git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        status, body, _ = self.request('POST', '/api/publish', {})
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)['status'], 'noop')

    def test_manager_ui_and_launcher_offer_local_workflow(self):
        ui = ROOT / 'tools/photo-manager.html'
        self.assertTrue(ui.exists(), 'drag and drop UI is missing')
        text = ui.read_text()
        for token in ['drop', 'type="file"', '/api/photos', '/api/delete', '/api/publish', 'location', 'year', 'camera', 'alt', 'https://bengrierson.com/photos/', 'textContent']:
            self.assertIn(token, text)
        self.assertNotIn('innerHTML', text)
        launcher = ROOT / 'Manage Photos.command'
        self.assertTrue(launcher.exists(), 'double-click launcher is missing')
        self.assertTrue(launcher.stat().st_mode & 0o111)
        self.assertIn('/usr/bin/python3', launcher.read_text())
        self.assertIn('Pillow', (ROOT / 'README.md').read_text())
        import subprocess
        result = subprocess.run(['/usr/bin/python3', str(ROOT / 'tools/photo_manager.py'), '--help'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn('--no-browser', result.stdout)

    def test_server_exposes_only_manager_routes(self):
        self.assertEqual(self.request('GET', '/')[0], 200)
        self.assertEqual(json.loads(self.request('GET', '/api/photos')[1]), [])
        for path in ['/private.txt', '/.git/config', '/tools/photo_manager.py', '/assets/photos/../../private.txt']:
            self.assertEqual(self.request('GET', path)[0], 404)
        self.assertEqual(self.request('GET', '/', headers={'Host': 'evil.example'})[0], 403)


if __name__ == '__main__':
    unittest.main()
