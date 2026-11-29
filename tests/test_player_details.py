"""Notch details: exact-source matching, bounded caches and renderer lifecycle."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux/share/monet/utilities'))
import player_details as details
from player import parse_lyrics
spec = importlib.util.spec_from_file_location('notch_mailbox', ROOT / 'linux/share/monet/spotify/notch_media.py')
mailbox = importlib.util.module_from_spec(spec); spec.loader.exec_module(mailbox)


class Response:
    def __init__(self, value): self.value = json.dumps(value).encode()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, n): return self.value[:n]


class PlayerSources(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, XDG_RUNTIME_DIR=self.temp.name); self.env.start()
        self.meta = {'xesam:title': 'Test song', 'xesam:artist': ['Test artist'],
                     'xesam:album': 'Test album', 'mpris:length': 180000000}
        self.record = {'trackName': 'Test song', 'artistName': 'Test artist', 'duration': 180,
                       'syncedLyrics': '[00:01.000]Synthetic first line\n[00:03.000]Synthetic second line'}

    def tearDown(self): self.env.stop(); self.temp.cleanup()

    def test_other_players_lookup_once_and_reuse_session_cache(self):
        with patch.object(details, 'urlopen', return_value=Response(self.record)) as fetch:
            first = details.online_lyrics(self.meta, parse_lyrics)
            second = details.online_lyrics(self.meta, parse_lyrics)
            self.assertEqual(first, second)
            self.assertEqual(first['timed'][1]['at'], 3000)
            self.assertEqual(first['provider'], 'LRCLIB')
            fetch.assert_called_once()
            self.assertIn('duration=180.0', fetch.call_args.args[0].full_url)
            path = next(Path(self.temp.name).rglob('*.json'))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_wrong_record_and_unknown_video_metadata_never_invent_lyrics(self):
        with patch.object(details, 'urlopen', return_value=Response(dict(self.record, duration=220))) as fetch:
            self.assertFalse(details.online_lyrics(self.meta, parse_lyrics)['timed'])
            self.assertEqual(details.online_lyrics({'xesam:title': 'A video'}, parse_lyrics)['status'], 'unsupported')
            fetch.assert_called_once()

    def test_network_failure_is_distinct_and_cached_briefly(self):
        with patch.object(details, 'urlopen', side_effect=TimeoutError) as fetch:
            self.assertEqual(details.online_lyrics(self.meta, parse_lyrics)['status'], 'unavailable')
            self.assertEqual(details.online_lyrics(self.meta, parse_lyrics)['status'], 'unavailable')
            fetch.assert_called_once()

    def test_rate_limit_retry_after_is_honoured(self):
        error = HTTPError('https://lrclib.net/api/get', 429, 'rate limit', {'Retry-After': '120'}, None)
        with patch.object(details, 'urlopen', side_effect=error), patch.object(details.time, 'time', return_value=100):
            details.online_lyrics(self.meta, parse_lyrics)
            value = json.loads(next(Path(self.temp.name).rglob('*.json')).read_text())
            self.assertEqual(value['expires'], 220)

    def test_cache_is_bounded(self):
        for number in range(22):
            details._save(details._cache_path(str(number)), {'text': 'test'}, 60)
        self.assertEqual(len(list(Path(self.temp.name).rglob('*.json'))), 16)

    def bridge(self):
        p = Path(self.temp.name) / 'monet-spotify-media.json'
        p.write_text(json.dumps({'url': 'http://127.0.0.1:12345/media/read', 'token': 'test'})); p.chmod(0o600)
        uri = 'spotify:track:' + 'A' * 22
        return p, uri, {'xesam:url': 'https://open.spotify.com/track/' + 'A' * 22}

    def test_spotify_uses_exact_uri_and_does_not_accept_stale_data(self):
        path, uri, meta = self.bridge()
        data = {'uri': uri, 'status': 'ok', 'queue': [{'id': '1', 'title': 'Next video', 'kind': 'video'}]}
        with patch.object(details, 'urlopen', return_value=Response(data)):
            result = details.spotify_details(meta, 'queue')
            self.assertEqual(result['queue'][0]['title'], 'Next video')
            self.assertTrue(result['queueReadOnly'])
        with patch.object(details, 'urlopen', return_value=Response(dict(data, uri=uri + 'B'))):
            self.assertEqual(details.spotify_details(meta, 'queue'), {})
        path.chmod(0o644)
        with patch.object(details, 'urlopen') as fetch:
            self.assertEqual(details.spotify_details(meta, 'queue'), {}); fetch.assert_not_called()

    def test_spotify_empty_queue_is_shared_and_timestamps_are_validated(self):
        _, uri, meta = self.bridge()
        with patch.object(details, 'urlopen', return_value=Response({'uri': uri, 'status': 'ok', 'queue': []})):
            self.assertEqual(details.spotify_details(meta, 'queue')['queue'], [])
        data = {'uri': uri, 'status': 'ok', 'lyrics': {'timed': [{'at': 20, 'text': 'b'}, {'at': 10, 'text': 'a'}], 'text': ''}}
        with patch.object(details, 'urlopen', return_value=Response(data)):
            self.assertEqual(details.spotify_details(meta, 'lyrics'), {})


class Mailbox(unittest.TestCase):
    def test_roundtrip_correlates_overlapping_requests_and_drops_late_replies(self):
        box = mailbox.Mailbox(); result = {}
        request = {'uri': 'spotify:track:test', 'detail': 'lyrics'}
        worker = threading.Thread(target=lambda: result.update(box.read(request)))
        worker.start()
        command = box.poll(.5)
        box.reply({'id': 'wrong', 'result': {'status': 'wrong'}})
        box.reply({'id': command['id'], 'result': {'status': 'ok'}})
        worker.join(1)
        self.assertEqual(result, {'status': 'ok'})
        self.assertFalse(box.pending)
        self.assertEqual(box.read(request, timeout=.001), {'status': 'unavailable'})
        self.assertEqual(box.poll(.001), {})
        box.close()

    def test_close_wakes_waiters_and_rejects_invalid_requests(self):
        box = mailbox.Mailbox(); result = {}
        with self.assertRaises(ValueError): box.read({'uri': 'https://example.org', 'detail': 'lyrics'})
        worker = threading.Thread(target=lambda: result.update(box.read({'uri': 'spotify:track:test', 'detail': 'queue'})))
        worker.start(); self.assertTrue(box.poll(.5)); box.close(); worker.join(1)
        self.assertEqual(result, {'status': 'unavailable'})


if __name__ == '__main__': unittest.main()
