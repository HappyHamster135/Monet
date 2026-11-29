"""Optional player adapters. Only run when a notch detail tab is requested."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

LIMIT = 512 * 1024


def spotify_uri(meta):
    value = str(meta.get('xesam:url', ''))
    match = re.fullmatch(r'(?:spotify:|https://open\.spotify\.com/)(track|episode)[:/]([A-Za-z0-9]{22})/?', value)
    if not match:
        match = re.fullmatch(r'/com/spotify/(track|episode)/([A-Za-z0-9]{22})', str(meta.get('mpris:trackid', '')))
    return 'spotify:' + ':'.join(match.groups()) if match else ''


def spotify_details(meta, detail):
    uri = spotify_uri(meta)
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not uri or not runtime:
        return {}
    try:
        path = Path(runtime) / 'monet-spotify-media.json'
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 2048:
            return {}
        config = json.loads(path.read_bytes())
        if not re.fullmatch(r'http://127\.0\.0\.1:\d+/media/read', config['url']):
            return {}
        request = Request(config['url'], json.dumps({'uri': uri, 'detail': detail}).encode(),
                          {'Authorization': 'Bearer ' + config['token'], 'Content-Type': 'application/json'})
        with urlopen(request, timeout=6) as response:
            body = response.read(LIMIT + 1)
        if len(body) > LIMIT:
            return {}
        data = json.loads(body)
        if data.get('uri') != uri or data.get('status') != 'ok':
            return {}
        if detail == 'queue':
            rows = data.get('queue')
            if not isinstance(rows, list):
                return {}
            queue = [{key: str(row.get(key, ''))[:2048] for key in ('id', 'title', 'artist', 'art', 'kind')}
                     for row in rows[:20] if isinstance(row, dict) and row.get('id')]
            return {'queue': queue, 'queueReadOnly': True, 'queueProvider': 'Spotify'}
        raw = data.get('lyrics', {})
        if not isinstance(raw, dict) or not isinstance(raw.get('timed'), list):
            return {}
        lines = raw['timed'][:10000]
        if any(not isinstance(line, dict) or not isinstance(line.get('text'), str)
               or not isinstance(line.get('at'), (int, float)) or not math.isfinite(line['at'])
               or not 0 <= line['at'] < 86400000 for line in lines):
            return {}
        if any(a['at'] > b['at'] for a, b in zip(lines, lines[1:])):
            return {}
        return {'lyrics': {'timed': lines, 'text': str(raw.get('text', ''))[:256 * 1024],
                           'provider': str(raw.get('provider', 'Spotify'))[:100]}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _cache_path(key):
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not runtime:
        return None
    path = Path(runtime) / 'monet-notch-lyrics'
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
        return None
    return path / (hashlib.sha256(key.encode()).hexdigest() + '.json')


def _cached(path):
    try:
        if path and path.stat().st_size <= LIMIT:
            data = json.loads(path.read_bytes())
            if data['expires'] > time.time() and isinstance(data['lyrics'], dict):
                return data['lyrics']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _save(path, result, ttl):
    if path is None:
        return
    try:
        # At most 16 small entries, removed with the login session. Includes
        # misses/errors so repeatedly opening the tab never hammers a service.
        entries = sorted(path.parent.glob('*.json'), key=lambda f: f.stat().st_mtime)
        for old in entries[:-15]:
            old.unlink(missing_ok=True)
        content = json.dumps({'expires': time.time() + ttl, 'lyrics': result}, ensure_ascii=False).encode()
        if len(content) > LIMIT:
            return
        fd, name = tempfile.mkstemp(dir=path.parent, prefix='.lyrics-')
        try:
            with os.fdopen(fd, 'wb') as output:
                output.write(content)
            os.replace(name, path)
        finally:
            Path(name).unlink(missing_ok=True)
    except OSError:
        pass


def online_lyrics(meta, parse):
    """Exact song lookup; don't guess lyrics for podcasts, radio or video titles."""
    title = str(meta.get('xesam:title', '')).strip()
    artists = meta.get('xesam:artist') or meta.get('xesam:albumArtist') or []
    artist = str(artists[0] if isinstance(artists, (list, tuple)) and artists else artists).strip()
    try:
        duration = float(meta.get('mpris:length', 0)) / 1000000
    except (ValueError, TypeError):
        duration = 0
    empty = {'timed': [], 'text': '', 'status': 'missing'}
    if not title or not artist or artist == '[]' or not 1 <= duration <= 3600:
        return dict(empty, status='unsupported')
    query = urlencode({'track_name': title[:512], 'artist_name': artist[:512],
                       'album_name': str(meta.get('xesam:album', ''))[:512], 'duration': round(duration, 2)})
    try:
        path = _cache_path(query)
    except OSError:
        path = None
    cached = _cached(path)
    if cached is not None:
        return cached
    result, ttl = empty, 600
    request = Request('https://lrclib.net/api/get?' + query,
                      headers={'User-Agent': 'Monet/0.9.9 (https://github.com/HappyHamster135/Monet)', 'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=3) as response:
            body = response.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError('Oversized lyrics response')
        data = json.loads(body)
        same = lambda value: unicodedata.normalize('NFKC', str(value)).casefold().strip()
        if (same(data.get('trackName')) == same(title) and same(data.get('artistName')) == same(artist)
                and abs(float(data.get('duration', 0)) - duration) <= 3):
            text = data.get('syncedLyrics') or data.get('plainLyrics') or ''
            if not isinstance(text, str):
                raise ValueError('Invalid lyrics')
            result = dict(parse(text), provider='LRCLIB', status='instrumental' if data.get('instrumental') else 'ok' if text else 'missing')
            ttl = 21600
    except HTTPError as error:
        if error.code != 404:
            result, ttl = dict(empty, status='unavailable'), 30
            if error.code == 429:
                try: ttl = max(30, min(3600, int(error.headers.get('Retry-After', '60'))))
                except ValueError: ttl = 60
    except (OSError, URLError, ValueError, TypeError, AttributeError):
        result, ttl = dict(empty, status='unavailable'), 30
    _save(path, result, ttl)
    return result
