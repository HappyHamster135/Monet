"""Local window movement and public lyric annotations for Monet Spotify.

Spotify's Linux CEF host consumes CSS drag regions without starting a move.
The X11 compatibility client can instead request the compositor's native move.
Window movement requires a focused Spotify window with button 1 held. Annotation
requests accept song metadata only, never arbitrary URLs or Spotify credentials.
"""
import ctypes as C
import ctypes.util
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading

ORIGIN = 'https://xpui.app.spotify.com'


class ClassHint(C.Structure):
    _fields_ = [('name', C.c_void_p), ('class_name', C.c_void_p)]


class Data(C.Union):
    _fields_ = [('b', C.c_char * 20), ('s', C.c_short * 10), ('l', C.c_long * 5)]


class Message(C.Structure):
    _fields_ = [('type', C.c_int), ('serial', C.c_ulong), ('send_event', C.c_int),
               ('display', C.c_void_p), ('window', C.c_ulong), ('message_type', C.c_ulong),
               ('format', C.c_int), ('data', Data)]


class Event(C.Union):
    _fields_ = [('message', Message), ('pad', C.c_long * 24)]


def begin_move():
    """Return False for releases, other apps, missing X11, and stale requests."""
    library = ctypes.util.find_library('X11')
    if not library:
        return False
    x = C.CDLL(library)
    def api(name, result, *args):
        fn = getattr(x, name)
        fn.restype, fn.argtypes = result, list(args)
        return fn
    ptr, win, integer = C.c_void_p, C.c_ulong, C.c_int
    wp, ip = C.POINTER(win), C.POINTER(integer)
    api('XOpenDisplay', ptr, C.c_char_p)
    api('XCloseDisplay', integer, ptr)
    api('XDefaultRootWindow', win, ptr)
    api('XGetInputFocus', integer, ptr, wp, ip)
    api('XQueryPointer', integer, ptr, win, wp, wp, ip, ip, ip, ip, C.POINTER(C.c_uint))
    api('XGetClassHint', integer, ptr, win, C.POINTER(ClassHint))
    api('XQueryTree', integer, ptr, win, wp, wp, C.POINTER(wp), C.POINTER(C.c_uint))
    api('XFree', integer, ptr)
    api('XInternAtom', win, ptr, C.c_char_p, integer)
    api('XSendEvent', integer, ptr, win, integer, C.c_long, C.POINTER(Event))
    api('XFlush', integer, ptr)
    api('XSync', integer, ptr, integer)
    api('XSetErrorHandler', ptr, ptr)
    api('XGetGeometry', integer, ptr, win, wp, ip, ip, C.POINTER(C.c_uint),
        C.POINTER(C.c_uint), C.POINTER(C.c_uint), C.POINTER(C.c_uint))
    display = x.XOpenDisplay(None)
    if not display:
        return False
    # A window can disappear between queries. Xlib's default handler exits the
    # process on BadWindow; a stale drag should simply fail instead.
    errors = []
    callback = C.CFUNCTYPE(integer, ptr, ptr)(lambda *_: errors.append(True) or 0)
    previous_handler = x.XSetErrorHandler(C.cast(callback, ptr))
    try:
        root = x.XDefaultRootWindow(display)
        focus, revert = win(), integer()
        x.XGetInputFocus(display, C.byref(focus), C.byref(revert))
        target = focus.value
        for _ in range(12):
            if target in (0, 1, root):
                return False
            hint = ClassHint()
            if x.XGetClassHint(display, target, C.byref(hint)):
                names = [C.string_at(p).decode(errors='replace').lower() if p else ''
                         for p in (hint.name, hint.class_name)]
                for p in (hint.name, hint.class_name):
                    if p:
                        x.XFree(p)
                if 'spotify' in names:
                    break
            tree_root, parent, children, count = win(), win(), wp(), C.c_uint()
            if not x.XQueryTree(display, target, C.byref(tree_root), C.byref(parent), C.byref(children), C.byref(count)):
                return False
            if children:
                x.XFree(children)
            target = parent.value
        else:
            return False
        pointer_root, child = win(), win()
        rx, ry, wx, wy, mask = integer(), integer(), integer(), integer(), C.c_uint()
        if not x.XQueryPointer(display, target, C.byref(pointer_root), C.byref(child),
                C.byref(rx), C.byref(ry), C.byref(wx), C.byref(wy), C.byref(mask)) \
                or mask.value & 0x1f00 != 256 or mask.value & (1 | 4 | 8 | 64):
            return False
        gx, gy, width, height, border, depth = integer(), integer(), C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
        if not x.XGetGeometry(display, target, C.byref(pointer_root), C.byref(gx), C.byref(gy),
                C.byref(width), C.byref(height), C.byref(border), C.byref(depth)) \
                or not (0 <= wx.value < width.value and 0 <= wy.value < height.value):
            return False
        message = Event()
        message.message.type = 33  # ClientMessage
        message.message.display = display
        message.message.window = target
        message.message.message_type = x.XInternAtom(display, b'_NET_WM_MOVERESIZE', 0)
        message.message.format = 32
        message.message.data.l[:] = [rx.value, ry.value, 8, 1, 1]  # move, button 1, application
        latest_focus = win()
        x.XGetInputFocus(display, C.byref(latest_focus), C.byref(revert))
        x.XSync(display, 0)
        if errors or latest_focus.value != focus.value:
            return False
        sent = x.XSendEvent(display, root, 0, (1 << 20) | (1 << 19), C.byref(message))
        x.XSync(display, 0)
        return bool(sent) and not errors
    finally:
        x.XCloseDisplay(display)
        x.XSetErrorHandler(previous_handler)


class Bridge:
    def __init__(self):
        token = secrets.token_urlsafe(32)
        spec = importlib.util.spec_from_file_location('monet_spotify_genius', Path(__file__).with_name('genius.py'))
        genius = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(genius)
        self.annotations = genius.Client()
        spec = importlib.util.spec_from_file_location('monet_spotify_notch_media', Path(__file__).with_name('notch_media.py'))
        media_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(media_module)
        self.media = media_module.Mailbox()
        media = self.media
        renderer_paths = ('/move', '/genius', '/media/commands', '/media/reply', '/media/changed')
        annotations, move_lock = self.annotations, threading.Lock()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, data=None):
                body = json.dumps(data, ensure_ascii=False).encode() if data is not None else b''
                self.send_response(status)
                self.send_header('Access-Control-Allow-Origin', ORIGIN)
                self.send_header('Access-Control-Allow-Methods', 'POST')
                self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type')
                self.send_header('Access-Control-Allow-Private-Network', 'true')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                try:
                    self.end_headers()
                    if body:
                        self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # The renderer cancelled after a line/song change.

            def do_OPTIONS(self):
                self.reply(204 if self.path in renderer_paths and self.headers.get('Origin') == ORIGIN else 403)

            def do_POST(self):
                host_read = self.path == '/media/read' and self.headers.get('Origin') is None
                renderer = self.path in renderer_paths and self.headers.get('Origin') == ORIGIN
                if (not (host_read or renderer)
                        or not hmac.compare_digest(self.headers.get('Authorization', '').encode(), ('Bearer ' + token).encode())
                        or self.headers.get('Transfer-Encoding')):
                    self.reply(403)
                    return
                if self.path.startswith('/media/'):
                    try:
                        length = int(self.headers.get('Content-Length', '0'))
                        limit = 512 * 1024 if self.path == '/media/reply' else 2048
                        if not 0 < length <= limit or self.headers.get('Content-Type') != 'application/json':
                            self.reply(400); return
                        payload = json.loads(self.rfile.read(length))
                        if not isinstance(payload, dict):
                            self.reply(400); return
                        if self.path == '/media/read':
                            self.reply(200, media.read(payload))
                        elif self.path == '/media/commands':
                            self.reply(200, media.poll())
                        elif self.path == '/media/reply':
                            media.reply(payload); self.reply(204)
                        else:
                            media.changed(payload); self.reply(204)
                    except (ValueError, TypeError):
                        self.reply(400)
                    return
                if self.path == '/genius':
                    try:
                        length = int(self.headers.get('Content-Length', '0'))
                        if not 0 < length <= 4096 or self.headers.get('Content-Type') != 'application/json':
                            self.reply(400); return
                        payload = json.loads(self.rfile.read(length))
                        if not isinstance(payload, dict):
                            self.reply(400); return
                        result = annotations.lookup(payload)
                    except (ValueError, TypeError):
                        self.reply(400); return
                    except (genius.Unavailable, OSError, KeyError, AttributeError):
                        self.reply(503, {'status': 'unavailable'}); return
                    self.reply(200, result)
                    return
                if self.headers.get('Content-Length', '0') != '0':
                    self.reply(403); return
                try:
                    with move_lock:
                        self.reply(204 if begin_move() else 409)
                except (OSError, TypeError):
                    self.reply(409)
        class Server(ThreadingHTTPServer):
            def get_request(self):
                connection, address = super().get_request()
                connection.settimeout(1)
                return connection, address
        self.server = Server(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.config = {'url': f'http://127.0.0.1:{self.server.server_port}/move',
                       'genius': f'http://127.0.0.1:{self.server.server_port}/genius',
                       'media': f'http://127.0.0.1:{self.server.server_port}/media', 'token': token}

    def start(self, resources):
        self.path = resources / 'xpui/monet-native.json'
        fd, temporary = tempfile.mkstemp(dir=self.path.parent, prefix='.monet-native-')
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(self.config, stream)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        self.media_path = None
        runtime = os.environ.get('XDG_RUNTIME_DIR')
        if runtime and Path(runtime).is_dir() and Path(runtime).stat().st_uid == os.getuid():
            self.media_path = Path(runtime) / 'monet-spotify-media.json'
            descriptor = {'url': self.config['media'] + '/read', 'token': self.config['token']}
            fd, temporary = tempfile.mkstemp(dir=runtime, prefix='.monet-spotify-media-')
            try:
                with os.fdopen(fd, 'w') as stream:
                    json.dump(descriptor, stream)
                os.replace(temporary, self.media_path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
        self.thread.start()

    def close(self):
        self.media.close()
        if getattr(self, 'media_path', None):
            try:
                if json.loads(self.media_path.read_text()).get('token') == self.config['token']:
                    self.media_path.unlink()
            except (OSError, ValueError):
                pass
        self.server.shutdown()
        self.server.server_close()
        try:
            if json.loads(self.path.read_text()) == self.config:
                self.path.unlink()
        except (OSError, ValueError):
            pass
