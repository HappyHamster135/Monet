"""Read public Genius annotations on demand; no Spotify credentials or disk cache.

Only song metadata enters this client. URLs and API paths are constructed here,
not supplied by the renderer. The public endpoints are also documented by the
LyricsGenius client: lyricsgenius/api/public_methods/{search,referent}.py.
"""
from collections import OrderedDict
import json
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class Unavailable(Exception):
    pass


def normalized(value):
    value = unicodedata.normalize('NFKD', str(value)).casefold()
    value = ''.join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r"['’ʼ]", '', value)
    return ' '.join(re.sub(r'[^\w]+', ' ', value, flags=re.UNICODE).split())


def title_key(value):
    # Preserve live, remix, acoustic, translation and other distinct versions.
    value = re.sub(r'\s*\((?:feat\.?|ft\.?|featuring)\s+[^)]*\)', '', value, flags=re.I)
    value = re.sub(r'\s*[-–(]\s*(?:\d{4}\s+)?remaster(?:ed)?(?:\s+\d{4})?\)?$', '', value, flags=re.I)
    return normalized(value)


def genius_url(value):
    if not isinstance(value, str):
        return ''
    try:
        parts = urlsplit(value)
        if parts.scheme == 'https' and parts.hostname in ('genius.com', 'www.genius.com') and not parts.username and not parts.password and parts.port in (None, 443):
            return value[:2048]
    except ValueError:
        pass
    return ''


def choose_song(hits, title, artists):
    wanted = title_key(title)
    primary = normalized(artists[0])
    for hit in hits:
        song = hit.get('result') or {}
        people = [song.get('primary_artist') or {}, *(song.get('primary_artists') or [])]
        if (title_key(song.get('title', '')) == wanted
                and primary in {normalized(p.get('name', '')) for p in people}
                and type(song.get('id')) is int and song['id'] > 0):
            return song
    return None


def clean_referents(items, song_id):
    result = []
    for ref in items:
        if ref.get('song_id') != song_id or ref.get('is_description') or ref.get('is_image'):
            continue
        fragment = ref.get('fragment')
        if not isinstance(fragment, str) or not fragment.strip():
            continue
        notes = []
        for note in ref.get('annotations') or []:
            text = (note.get('body') or {}).get('plain')
            url = genius_url(note.get('url'))
            if note.get('deleted') or note.get('state') == 'rejected' or not isinstance(text, str) or not text.strip() or not url:
                continue
            authors = [str((a.get('user') or {}).get('name') or (a.get('user') or {}).get('login') or '')[:100]
                       for a in (note.get('authors') or [])[:5]]
            notes.append({'id': note.get('id'), 'text': text[:16000], 'url': url,
                          'verified': note.get('verified') is True, 'state': str(note.get('state', ''))[:30],
                          'authors': [name for name in authors if name]})
        if notes:
            result.append({'id': ref.get('id'), 'fragment': fragment[:4000], 'annotations': notes[:3]})
    return result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Unavailable('redirect')


class Client:
    def __init__(self):
        self.cache = OrderedDict()
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(2)

    def request(self, path, params, deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Unavailable('timeout')
        request = Request('https://genius.com/api/' + path + '?' + urlencode(params),
                          headers={'User-Agent': 'Monet/0.9.9 (lyrics annotations)', 'Accept': 'application/json'})
        try:
            with build_opener(NoRedirect).open(request, timeout=min(6, remaining)) as response:
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise Unavailable('oversize')
                data = json.loads(raw)
                if data.get('meta', {}).get('status', 200) != 200 or not isinstance(data.get('response'), dict):
                    raise Unavailable('response')
                return data['response']
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
            raise Unavailable('network') from error

    def lookup(self, payload):
        title, artists = payload.get('title'), payload.get('artists')
        if (set(payload) != {'title', 'artists'} or not isinstance(title, str) or not 1 <= len(title.strip()) <= 300
                or not isinstance(artists, list) or not 1 <= len(artists) <= 8
                or any(not isinstance(a, str) or not 1 <= len(a.strip()) <= 160 for a in artists)):
            raise ValueError('song metadata')
        key = (title_key(title), tuple(normalized(a) for a in artists))
        with self.lock:
            cached = self.cache.get(key)
            if cached and time.monotonic() - cached[0] < 900:
                self.cache.move_to_end(key)
                return cached[1]
        if not self.slots.acquire(blocking=False):
            raise Unavailable('busy')
        try:
            deadline = time.monotonic() + 20
            response = self.request('search/song', {'q': title + ' ' + artists[0], 'per_page': 5}, deadline)
            hits = [hit for section in response.get('sections', []) for hit in section.get('hits', [])]
            song = choose_song(hits, title, artists)
            result = {'status': 'unmatched', 'referents': []}
            if song:
                refs = []
                for page in range(1, 5):
                    response = self.request('referents', {'song_id': song['id'], 'per_page': 50, 'page': page, 'text_format': 'plain'}, deadline)
                    items = response.get('referents')
                    if not isinstance(items, list):
                        raise Unavailable('referents')
                    refs.extend(clean_referents(items, song['id']))
                    if len(items) < 50:
                        break
                result = {'status': 'ok', 'song': {'id': song['id'], 'title': song['title'], 'url': genius_url(song.get('url'))}, 'referents': refs}
            with self.lock:
                self.cache[key] = (time.monotonic(), result)
                while len(self.cache) > 24:
                    self.cache.popitem(last=False)
            return result
        finally:
            self.slots.release()
