"""Song matching, public annotation boundaries and bounded in-memory reuse."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'linux/share/monet/spotify/genius.py'
spec = importlib.util.spec_from_file_location('spotify_genius_test', path)
genius = importlib.util.module_from_spec(spec)
spec.loader.exec_module(genius)


def hit(title='Test song', artist='Test artist', id=10):
    return {'result': {'id': id, 'title': title, 'primary_artist': {'name': artist}, 'url': 'https://genius.com/test-lyrics'}}


def referent(**extra):
    return {'song_id': 10, 'id': 20, 'fragment': 'Synthetic selected line', 'annotations': [
        {'id': 30, 'body': {'plain': 'Synthetic annotation.'}, 'url': 'https://genius.com/30/test', 'state': 'accepted',
         'authors': [{'user': {'name': 'Contributor'}}], 'verified': False}], **extra}


class Genius(unittest.TestCase):
    def test_matches_title_and_primary_artist_not_cover_or_translation(self):
        self.assertEqual(genius.choose_song([hit(artist='Cover artist'), hit()], 'Test song', ['Test artist'])['id'], 10)
        for candidate in (hit(artist='Another artist'), hit(title='Test song (English translation)'), hit(title='Test song (Live)'), hit(title='Test song remix')):
            self.assertIsNone(genius.choose_song([candidate], 'Test song', ['Test artist']))
        self.assertIsNone(genius.choose_song([hit()], 'Test song (Acoustic)', ['Test artist']))

    def test_matches_typography_features_and_remasters(self):
        self.assertEqual(genius.title_key('Don’t go – 2024 Remaster'), genius.title_key("Don't go"))
        self.assertEqual(genius.title_key('Song (feat. Someone)'), 'song')
        self.assertIsNotNone(genius.choose_song([hit('Été', 'Beyoncé')], 'Ete', ['Beyonce']))

    def test_only_safe_source_urls(self):
        for url in ('http://genius.com/test', 'https://genius.com.evil.test/a', 'javascript:alert(1)', 'https://user@genius.com/test', 'https://genius.com:999/test', '//genius.com/test'):
            self.assertEqual(genius.genius_url(url), '')
        self.assertEqual(genius.genius_url('https://genius.com/30/test'), 'https://genius.com/30/test')

    def test_plain_text_and_attribution_no_description_or_deleted_notes(self):
        ref = referent()
        cleaned = genius.clean_referents([ref, referent(song_id=11), referent(is_description=True)], 10)
        self.assertEqual(len(cleaned), 1)
        note = cleaned[0]['annotations'][0]
        self.assertEqual(note['authors'], ['Contributor'])
        self.assertFalse(note['verified'])
        self.assertEqual(note['text'], 'Synthetic annotation.')
        ref['annotations'][0]['deleted'] = True
        self.assertEqual(genius.clean_referents([ref], 10), [])

    def test_invalid_payload_does_not_send_a_request(self):
        client = genius.Client()
        with patch.object(client, 'request') as request:
            for payload in ({}, {'title':'Song','artists':[]}, {'title':'Song','artists':['A'],'url':'https://example.com'}, {'title':'x'*301,'artists':['A']}, {'title':'Song','artists':['A']*9}):
                with self.assertRaises(ValueError):client.lookup(payload)
            request.assert_not_called()

    def test_public_metadata_query_and_cache(self):
        client = genius.Client(); payload = {'title':'Test song','artists':['Test artist']}
        with patch.object(client, 'request', side_effect=[{'sections':[{'hits':[hit()]}]}, {'referents':[referent()]}]) as request:
            first = client.lookup(payload)
            self.assertEqual(client.lookup(payload), first)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(request.call_args_list[0].args[0:2], ('search/song', {'q':'Test song Test artist','per_page':5}))
            self.assertEqual(first['status'], 'ok')
            self.assertEqual(len(first['referents']), 1)
        self.assertLessEqual(len(client.cache), 24)

    def test_unmatched_song_does_not_fetch_wrong_referents(self):
        client = genius.Client()
        with patch.object(client, 'request', return_value={'sections':[{'hits':[hit(artist='Other')]}]}) as request:
            self.assertEqual(client.lookup({'title':'Test song','artists':['Test artist']})['status'], 'unmatched')
            self.assertEqual(request.call_count, 1)

    def test_failure_does_not_poison_retry_and_busy_does_not_queue(self):
        client = genius.Client(); payload = {'title':'Test song','artists':['Test artist']}
        with patch.object(client, 'request', side_effect=genius.Unavailable('offline')):
            with self.assertRaises(genius.Unavailable):client.lookup(payload)
        self.assertFalse(client.cache)
        client.slots.acquire();client.slots.acquire()
        with patch.object(client, 'request') as request:
            with self.assertRaises(genius.Unavailable):client.lookup(payload)
            request.assert_not_called()
        client.slots.release();client.slots.release()

    def test_referents_paginate_and_cache_is_bounded(self):
        client = genius.Client()
        with patch.object(client, 'request', side_effect=[{'sections':[{'hits':[hit()]}]}, {'referents':[referent()]*50}, {'referents':[referent(id=99)]}]) as request:
            result = client.lookup({'title':'Test song','artists':['Test artist']})
            self.assertEqual(len(result['referents']), 51)
            self.assertEqual(request.call_args.args[1]['page'], 2)
        with patch.object(client, 'request', return_value={'sections':[]}):
            for i in range(26):client.lookup({'title':f'Unmatched {i}', 'artists':['Test artist']})
        self.assertEqual(len(client.cache), 24)


if __name__ == '__main__':unittest.main()
