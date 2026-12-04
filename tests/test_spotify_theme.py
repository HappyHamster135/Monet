"""Local Spotify trial: original resources and the update escape hatch."""
import hashlib
import configparser
import fcntl
import http.client
import importlib.util
from importlib.machinery import SourceFileLoader
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path)))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


prepare = module('spotify_theme', ROOT / 'tools/prepare-spotify-theme.py')
launcher = module('spotify_launcher', ROOT / 'linux/libexec/monet-spotify-preview')
native = module('spotify_native', ROOT / 'linux/share/monet/spotify/native.py')
STYLE = '.shell{display:grid;grid-template:"left-sidebar main-view" "now-playing-bar now-playing-bar";}' + ''.join(
    '.' + name.lower() + '{grid-area:' + area + ';}' for name, area in prepare.SLOTS.items())
SUBFEED = ('if(g?.__typename!=="HomeResponsePayload")return error;'
           'let f=g.sectionContainer.sections.items;'
           'return f[0]?.sectionItems?.items?.length===0?empty:render('
           '{container:g.sectionContainer,greeting:null,showDsaMessage:!1,enableFeedBaseline:!0});')


class Theme(unittest.TestCase):
    def test_subfeed_patch_preserves_renderer_and_skips_unrecognized_bundles(self):
        with tempfile.TemporaryDirectory() as temporary:
            page = Path(temporary)
            path = page / 'home-subfeed.js'
            self.assertEqual(prepare.prepare_home_subfeed(page), [])
            path.write_text(SUBFEED)
            self.assertEqual(prepare.prepare_home_subfeed(page), ['home-subfeed.js'])
            patched = path.read_text()
            self.assertEqual(patched, SUBFEED.replace('f[0]?.sectionItems?.items?.length===0?',
                             'f.every(e=>e?.sectionItems?.items?.length===0)?'))
            self.assertEqual(prepare.prepare_home_subfeed(page), [])
            self.assertEqual(path.read_text(), patched)
            for unknown in (SUBFEED * 2, SUBFEED.replace('HomeResponsePayload', 'NewHomePayload')):
                path.write_text(unknown)
                self.assertEqual(prepare.prepare_home_subfeed(page), [])
                self.assertEqual(path.read_text(), unknown)

    def test_home_limit_patch_preserves_native_fallback_and_skips_unknown_bundles(self):
        with tempfile.TemporaryDirectory() as temporary:
            page = Path(temporary)
            original = ('k=(()=>{var e,t;let a=(e=(0,t6.J)(),true);'
                        'let message="dwp-lazy-shelves-error";setTimeout(()=>{},3e3);return null})()')
            source = 'const ' + original + ',T=k?b.slice(0,k):b;'
            known = page / 'home.js'
            known.write_text(source)
            unknown = page / 'other.js'
            unknown.write_text('const home = nativeHome();')
            self.assertEqual(prepare.prepare_home(page), ['home.js'])
            self.assertIn('window.MonetHome.useLimit(n,b.length,t)', known.read_text())
            self.assertIn(':' + original[2:] + ',T=', known.read_text())
            self.assertEqual(unknown.read_text(), 'const home = nativeHome();')
            before = known.read_text()
            self.assertEqual(prepare.prepare_home(page), [])
            self.assertEqual(known.read_text(), before)

    def test_default_launcher_uses_existing_app_identity_and_preserves_custom_launcher(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            desktop = home / '.local/share/applications/com.spotify.Client.desktop'
            desktop.parent.mkdir(parents=True)
            desktop.write_text('[Desktop Entry]\nName=My Spotify\nExec=custom-spotify %U\n')
            original = desktop.read_bytes()
            prepare.install_launchers(home, default=True)
            prepare.install_launchers(home, default=True)
            entry = configparser.ConfigParser(interpolation=None)
            entry.read(desktop)
            self.assertEqual(entry['Desktop Entry']['Name'], 'Spotify')
            self.assertIn('monet-spotify-preview" %U', entry['Desktop Entry']['Exec'])
            self.assertIn('x-scheme-handler/spotify', entry['Desktop Entry']['MimeType'])
            self.assertIn('--original', entry['Desktop Action Original']['Exec'])
            self.assertEqual(desktop.with_suffix('.desktop.before-monet').read_bytes(), original)
            preview = (desktop.parent / 'org.monet.SpotifyPreview.desktop').read_text()
            self.assertIn('NoDisplay=true', preview)
            for property_name in ('StartupWMClass=', 'MimeType=', 'X-Flatpak='):
                self.assertNotIn(property_name, preview)
            self.assertIn('monet-spotify-preview" %U', preview)
            self.assertEqual((home / '.local/lib/monet/spotify/genius.py').read_bytes(),
                             (ROOT / 'linux/share/monet/spotify/genius.py').read_bytes())

    def test_resolves_layout_roles_and_rejects_unknown_layout(self):
        slots = prepare.bindings(STYLE + '.player.cinema{grid-area:now-playing-bar;}')
        self.assertEqual(slots['PLAYER'], '.player')
        self.assertEqual(slots['SHELL'], '.shell')
        with self.assertRaisesRegex(ValueError, 'Spotify layout changed'):
            prepare.compile_css(STYLE.replace('grid-area:main-view;', 'grid-area:new-main;'))

    def test_archive_cannot_escape_trial_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'bad.spa'
            for name in ('../outside', '/outside'):
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr(name, 'untrusted')
                with self.assertRaises(ValueError):
                    prepare.extract(archive, root / 'out')
            self.assertFalse((root / 'outside').exists())

    def test_prepare_preserves_installed_resources_and_update_falls_back(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            installation = root / 'installed-commit'
            apps = installation / 'files/extra/share/spotify/Apps'
            apps.mkdir(parents=True)
            for name in ('xpui', 'login'):
                with zipfile.ZipFile(apps / (name + '.spa'), 'w') as z:
                    z.writestr('index.html', '<html><head></head><body>Spotify</body></html>')
                    z.writestr('xpui-snapshot.css', STYLE)
                    if name == 'xpui':
                        z.writestr('home-subfeed.js', SUBFEED)
            original = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in apps.iterdir()}
            output = root / 'trial'
            manifest = prepare.prepare(output, installation)
            self.assertEqual(manifest['homeSubfeedEmptyState'], ['home-subfeed.js'])
            self.assertNotEqual((output / 'xpui/home-subfeed.js').read_text(), SUBFEED)
            self.assertEqual(original, {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in apps.iterdir()})
            for name in ('xpui', 'login'):
                html = (output / name / 'index.html').read_text()
                self.assertLess(html.index('/monet-lyrics.js'), html.index('/monet-theme.js'))
                self.assertLess(html.index('/monet-notch-media.js'), html.index('/monet-theme.js'))
                self.assertEqual((output / name / 'monet-notch-media.js').read_bytes(),
                                 (ROOT / 'linux/share/monet/spotify/notch-media.js').read_bytes())
                self.assertLess(html.index('/monet-home.js'), html.index('/monet-theme.js'))
                self.assertLess(html.index('/monet-performance.js'), html.index('/monet-home.js'))
                self.assertEqual((output / name / 'monet-performance.js').read_bytes(),
                                 (ROOT / 'linux/share/monet/spotify/performance.js').read_bytes())
                self.assertLess(html.index('/monet-personal-cache.js'), html.index('/monet-theme.js'))
                self.assertEqual((output / name / 'monet-personal-cache.js').read_bytes(),
                                 (ROOT / 'linux/share/monet/spotify/personal-cache.js').read_bytes())
                self.assertEqual((output / name / 'monet-lyrics.js').read_bytes(),
                                 (ROOT / 'linux/share/monet/spotify/lyrics.js').read_bytes())
                self.assertNotIn('@PLAYER@', (output / name / 'monet.css').read_text())
            self.assertTrue(launcher.compatible(output, installation))
            self.assertFalse(launcher.compatible(output, root / 'next-commit'))
            (output / 'xpui/monet-lyrics.js').rename(output / 'xpui/lyrics-missing')
            self.assertFalse(launcher.compatible(output, installation))
            (output / 'xpui/lyrics-missing').rename(output / 'xpui/monet-lyrics.js')
            (output / 'xpui/monet-performance.js').rename(output / 'xpui/performance-missing')
            self.assertFalse(launcher.compatible(output, installation))
            (output / 'xpui/performance-missing').rename(output / 'xpui/monet-performance.js')
            (output / 'xpui/monet.css').unlink()
            self.assertFalse(launcher.compatible(output, installation))
            prepare.prepare(output, installation)
            self.assertTrue((root / 'trial.previous/monet-theme.json').exists())
            self.assertTrue(launcher.compatible(output, installation))

    def test_missing_or_invalid_manifest_uses_original(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.assertFalse(launcher.compatible(root, root))
            (root / 'monet-theme.json').write_text('{invalid')
            self.assertFalse(launcher.compatible(root, root))
            (root / 'monet-theme.json').write_text(json.dumps({'state': 'appearance-trial'}))
            self.assertFalse(launcher.compatible(root, root))

    def test_packaged_sources_include_latest_features_and_refresh_without_spotify_update(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'package/share/monet/spotify/source'
            prepare.bundle_source(source)
            self.assertTrue((source / 'linux/libexec/monet-spotify-preview').is_file())
            for name in ('theme.js', 'personal-cache.js', 'lyrics.js', 'home.js', 'performance.js', 'native.py', 'genius.py', 'notch-media.js', 'notch_media.py'):
                self.assertEqual((source / 'linux/share/monet/spotify' / name).read_bytes(),
                                 (ROOT / 'linux/share/monet/spotify' / name).read_bytes())
            bundled = module('spotify_release_source', source / 'tools/prepare-spotify-theme.py')
            installation = root / 'same-spotify-version'
            apps = installation / 'files/extra/share/spotify/Apps'
            apps.mkdir(parents=True)
            for name in ('xpui', 'login'):
                with zipfile.ZipFile(apps / (name + '.spa'), 'w') as archive:
                    archive.writestr('index.html', '<html><head></head></html>')
                    archive.writestr('xpui-snapshot.css', STYLE)
            output = root / 'Apps'
            bundled.prepare(output, installation)
            with patch.object(launcher.subprocess, 'run') as run:
                self.assertTrue(launcher.refresh(output, installation, source))
                run.assert_not_called()
            theme = source / 'linux/share/monet/spotify/theme.js'
            theme.write_text(theme.read_text() + '\n// New Monet update\n')
            (source / 'revision').write_text(bundled.source_revision() + '\n')
            with patch.object(launcher.subprocess, 'run',
                              side_effect=lambda *args, **kwargs: bundled.prepare(output, installation)) as run:
                self.assertTrue(launcher.refresh(output, installation, source))
                self.assertTrue(launcher.refresh(output, installation, source))
                run.assert_called_once()
            self.assertEqual((output / 'xpui/monet-theme.js').read_bytes(), theme.read_bytes())

    def test_original_launch_keeps_uri_as_data_and_waits_for_client(self):
        uri = 'spotify:track:example'
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict(launcher.os.environ, {'XDG_RUNTIME_DIR': temporary}), \
             patch.object(launcher, 'already_running', return_value=False), \
             patch.object(launcher, 'refresh', side_effect=AssertionError('original must skip refresh')), \
             patch.object(launcher.sys, 'argv', ['preview', '--original', uri]), \
             patch.object(launcher.subprocess, 'check_output', return_value='/installed/commit\n'), \
             patch.object(launcher.os, 'execvp') as execute:
            launcher.main()
        command = execute.call_args.args[1]
        self.assertEqual(command[-1], uri)
        self.assertNotIn('--original', command)
        self.assertNotIn('--app-directory', ' '.join(command))
        self.assertIn('; wait', command[command.index('-c') + 1])

    def test_second_launch_forwards_without_replacing_native_bridge(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict(launcher.os.environ, {'XDG_RUNTIME_DIR': temporary}), \
             patch.object(launcher.sys, 'argv', ['preview', 'spotify:playlist:example']), \
             patch.object(launcher.os, 'execvp') as execute, \
             patch.object(launcher, 'compatible', side_effect=AssertionError('must not rebuild a live client')):
            with open(Path(temporary) / 'monet-spotify-preview.lock', 'a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(launcher.main(), 0)
            self.assertEqual(execute.call_args.args[1][-1], 'spotify:playlist:example')

    def test_installed_source_rebuilds_update_without_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            prepare.install_launchers(home, default=True)
            source = home / '.local/lib/monet/spotify/source'
            bundled = module('spotify_bundled', source / 'tools/prepare-spotify-theme.py')
            output = home / 'theme/Apps'
            def installation(commit, css=STYLE):
                location = home / commit
                apps = location / 'files/extra/share/spotify/Apps'
                apps.mkdir(parents=True)
                for name in ('xpui', 'login'):
                    with zipfile.ZipFile(apps / (name + '.spa'), 'w') as z:
                        z.writestr('index.html', '<html><head></head><body>Spotify</body></html>')
                        z.writestr('xpui-snapshot.css', css)
                return location
            first, second = installation('first'), installation('second')
            bundled.prepare(output, first)
            def rebuild(command, **kwargs):
                self.assertEqual(command[1:], [str(source / 'tools/prepare-spotify-theme.py'),
                                              '--output', str(output)])
                bundled.prepare(output, second)
            with patch.object(launcher.subprocess, 'run', side_effect=rebuild) as run:
                self.assertTrue(launcher.refresh(output, second, source))
                run.assert_called_once()
                self.assertTrue(launcher.refresh(output, second, source))
                run.assert_called_once()  # No rebuild on an ordinary relaunch.
            self.assertTrue(launcher.compatible(output.with_name('Apps.previous'), first))
            self.assertEqual((output / 'xpui/monet-theme.js').read_bytes(),
                             (source / 'linux/share/monet/spotify/theme.js').read_bytes())
            incompatible = installation('third', '.unknown{display:block}')
            with self.assertRaises(ValueError):
                bundled.prepare(output, incompatible)
            self.assertTrue(launcher.compatible(output, second))
            with patch.object(launcher.subprocess, 'run',
                              side_effect=launcher.subprocess.CalledProcessError(1, 'builder')):
                self.assertFalse(launcher.refresh(output, incompatible, source))
            self.assertFalse(launcher.refresh(output, incompatible, home / 'missing-source'))
            self.assertTrue(launcher.compatible(output, second))

    def test_failed_refresh_opens_original_without_theme_arguments(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict(launcher.os.environ, {'XDG_RUNTIME_DIR': temporary}), \
             patch.object(launcher, 'already_running', return_value=False), \
             patch.object(launcher, 'refresh', return_value=False), \
             patch.object(launcher.sys, 'argv', ['preview']), \
             patch.object(launcher.subprocess, 'check_output', return_value='/installed/new\n'), \
             patch.object(launcher.os, 'execvp') as execute:
            launcher.main()
            self.assertEqual(execute.call_args.args[1], launcher.original_command([]))


class NativeBridge(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.resources = Path(self.temp.name)
        (self.resources / 'xpui').mkdir()
        self.bridge = native.Bridge()
        self.bridge.start(self.resources)
        self.original_move = native.begin_move
        self.move = patch.object(native, 'begin_move', return_value=True)
        self.mock_move = self.move.start()

    def tearDown(self):
        self.bridge.close()
        self.move.stop()
        self.temp.cleanup()

    def request(self, method='POST', path='/move', headers=None, body=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.bridge.server.server_port, timeout=2)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            response.read()
            return response.status
        finally:
            connection.close()

    def authorized(self):
        return {'Origin': native.ORIGIN, 'Authorization': 'Bearer ' + self.bridge.config['token']}

    def test_valid_drag_and_stale_release(self):
        self.assertEqual(self.request(headers=self.authorized()), 204)
        self.mock_move.assert_called_once()
        self.mock_move.return_value = False
        self.assertEqual(self.request(headers=self.authorized()), 409)

    def test_rejects_other_origins_missing_tokens_paths_and_payloads(self):
        for headers in ({}, {'Origin': native.ORIGIN},
                        dict(self.authorized(), Origin='https://other.example'),
                        dict(self.authorized(), Authorization='Bearer invalid')):
            self.assertEqual(self.request(headers=headers), 403)
        self.assertEqual(self.request(path='/other', headers=self.authorized()), 403)
        self.assertEqual(self.request(body='payload', headers=self.authorized()), 403)
        self.mock_move.assert_not_called()

    def test_preflight_never_moves_a_window(self):
        self.assertEqual(self.request('OPTIONS', headers={'Origin': native.ORIGIN}), 204)
        self.assertEqual(self.request('OPTIONS', headers={'Origin': 'https://other.example'}), 403)
        self.mock_move.assert_not_called()

    def test_annotation_endpoint_requires_origin_and_token_and_metadata_only(self):
        payload = json.dumps({'title': 'Synthetic song', 'artists': ['Synthetic artist']})
        headers = dict(self.authorized(), **{'Content-Type': 'application/json'})
        with patch.object(self.bridge.annotations, 'lookup', return_value={'status': 'ok', 'referents': []}) as lookup:
            self.assertEqual(self.request(path='/genius', headers=headers, body=payload), 200)
            lookup.assert_called_once_with(json.loads(payload))
            self.assertEqual(self.request(path='/genius', headers={'Content-Type': 'application/json'}, body=payload), 403)
            self.assertEqual(self.request(path='/genius', headers=dict(headers, Origin='https://evil.example'), body=payload), 403)
            self.assertEqual(self.request(path='/genius', headers=headers, body='x' * 4097), 400)
            self.assertEqual(self.request(path='/genius', headers=headers, body='[]'), 400)
            self.assertEqual(lookup.call_count, 1)
        self.mock_move.assert_not_called()

    def test_media_channel_is_origin_separated_and_does_not_block_drag(self):
        renderer = dict(self.authorized(), **{'Content-Type': 'application/json'})
        host = {key: value for key, value in renderer.items() if key != 'Origin'}
        payload = json.dumps({'uri': 'spotify:track:test', 'detail': 'queue'})
        with patch.object(self.bridge.media, 'read', return_value={'status': 'ok', 'queue': []}) as read:
            self.assertEqual(self.request(path='/media/read', headers=host, body=payload), 200)
            read.assert_called_once()
            self.assertEqual(self.request(path='/media/read', headers=renderer, body=payload), 403)
            self.assertEqual(self.request(path='/media/reply', headers=host, body='{}'), 403)
            self.assertEqual(self.request(path='/media/reply', headers=renderer, body='[]'), 400)
            self.assertEqual(self.request(path='/media/reply', headers=dict(renderer, **{'Content-Length': str(512 * 1024 + 1)}), body=''), 400)
        self.assertEqual(self.request(headers=self.authorized()), 204)

    def test_slow_annotations_do_not_block_window_movement(self):
        import threading
        started, release = threading.Event(), threading.Event()
        def slow(_):
            started.set(); release.wait(2); return {'status': 'ok', 'referents': []}
        headers = dict(self.authorized(), **{'Content-Type': 'application/json'})
        with patch.object(self.bridge.annotations, 'lookup', side_effect=slow):
            worker = threading.Thread(target=lambda: self.request(path='/genius', headers=headers,
                                      body=json.dumps({'title':'Song','artists':['Artist']})))
            worker.start()
            try:
                self.assertTrue(started.wait(1))
                self.assertEqual(self.request(headers=self.authorized()), 204)
            finally:
                release.set(); worker.join(2)

    def test_credentials_are_private_and_cleanup_preserves_a_new_owner(self):
        self.assertEqual(self.bridge.path.stat().st_mode & 0o777, 0o600)
        replacement = {'url': 'new owner', 'token': 'new token'}
        self.bridge.path.write_text(json.dumps(replacement))
        self.bridge.close()
        self.assertEqual(json.loads(self.bridge.path.read_text()), replacement)

    def test_no_display_does_not_move(self):
        with patch.dict(native.os.environ, {'DISPLAY': ''}):
            self.assertFalse(self.original_move())


if __name__ == '__main__':
    unittest.main()
