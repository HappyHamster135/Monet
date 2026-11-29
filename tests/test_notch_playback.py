"""Exercise track-specific notch controls against an MPRIS player with same-titled tracks."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import time
import unittest

from tools.test import private_session, stop

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "linux/share/plasma/plasmoids/org.monet.notch/contents/ui"
NATIVE = importlib.util.find_spec("PySide6") and any(
    Path("/usr").glob("lib*/qt6/qml/org/kde/plasma/private/mpris/qmldir"))


@unittest.skipUnless(NATIVE, "requires Qt and Plasma media controls")
class NotchPlayback(unittest.TestCase):
    def run_fixture(self, mode):
        with private_session() as env:
            probe = subprocess.run([sys.executable, "-m", "tests.test_notch_playback", mode],
                                   env=env, cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(probe.returncode, 0, probe.stdout + probe.stderr)

    def test_detail_tabs_reuse_models_and_slow_lyrics_do_not_block_the_queue(self):
        self.run_fixture("--details")

    def test_spotify_queue_notification_refreshes_an_open_detail_view(self):
        self.run_fixture("--bridge")

    def test_scrub_belongs_to_the_track_that_was_pressed(self):
        self.run_fixture("--fixture")

    def test_queued_play_waits_for_the_chosen_track_and_service(self):
        self.run_fixture("--queue")


def fixture(queue, bridge=False, details=False):
    import dbus
    from PySide6.QtCore import QPointF, Qt, QUrl
    from PySide6.QtQuick import QQuickItem, QQuickView
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    scene = Path.home() / "MusicTest.qml"
    scene.write_text('''import QtQuick
import org.kde.plasma.private.mpris as Mpris
import "''' + UI.as_uri() + '''" as Monet
Item {
    id: root
    property string queueOwner: ""
    width: 400; height: 290
    function i18n(text) { return text }
    Mpris.Mpris2Model { id: players }
    Monet.QueuePlayback { id: action; objectName: "queuePlayback" }
    function choose(owner, track) { action.choose(owner, musicPage.trackId, track, players.currentPlayer) }
    Monet.Music {
        id: musicPage
        objectName: "music"; anchors.fill: parent; visible: !root.queueOwner
        sources: players; player: players.currentPlayer
        playing: false; view: 0; formatDuration: ms => String(ms)
    }
    Loader {
        anchors.fill: parent; active: !!root.queueOwner
        sourceComponent: Monet.NotchQueue {
            player: players.currentPlayer
            playback: action; service: "org.mpris.MediaPlayer2.Music"; track: musicPage.trackId; fresh: true
            snapshot: ({owner: root.queueOwner, service: service, trackId: track,
                        queue: [{id:"/missing",title:"First",artist:"",art:""}, {id:"/other",title:"Second",artist:"",art:""}]})
        }
    }
}''')
    view = QQuickView()
    view.setSource(QUrl.fromLocalFile(str(scene)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    music = view.rootObject().findChild(QQuickItem, "music")
    slider = music.findChild(QQuickItem, "notchPlaybackPosition")
    events = Path.home() / "events"

    def wait(check, label):
        until = time.monotonic() + 4
        while time.monotonic() < until:
            if check():
                return
            QTest.qWait(20)
        raise AssertionError(label)

    def at(fraction):
        return slider.mapToScene(QPointF(slider.width() * fraction, slider.height() / 2)).toPoint()

    proc = subprocess.Popen([sys.executable, str(ROOT / "tests/fixtures/media-keys-wayland.py"), "--player", "spotify" if bridge else "Music"],
                            start_new_session=True)
    try:
        wait(lambda: music.property("trackId") == "/sample" and slider.isEnabled(), "first track")
        if details:
            import json
            from shiboken6 import isValid
            log = Path.home() / 'detail-calls.jsonl'
            delay = Path.home() / 'slow-lyrics'
            helper = Path.home() / 'detail-reader.py'
            helper.write_text("""import json,sys,time
from pathlib import Path
selection=json.loads(bytes.fromhex(sys.argv[1]))
with (Path.home()/'detail-calls.jsonl').open('a') as stream:stream.write(json.dumps(selection)+'\\n')
if selection['detail']=='lyrics' and (Path.home()/'slow-lyrics').exists():time.sleep(.6)
result={key:selection[key] for key in ('service','trackId')};result['owner']=':1.999'
if selection['detail']=='lyrics':
 result['lyrics']={'timed':[{'at':i*1000,'text':'Synthetic line '+str(i)} for i in range(40)],'text':''}
else:
 result['queue']=[{'id':'/queue/'+str(i),'title':'Next '+str(i),'artist':'Test','art':''} for i in range(20)]
print(json.dumps(result))
""")
            music.setProperty('readerCommand', '/usr/bin/python3 ' + repr(str(helper)) + ' ')
            def calls():
                return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            def snapshot(request):
                return request.property('snapshot').toVariant()
            lyrics = music.findChild(QQuickItem, 'notchLyricsRequest')
            upcoming = music.findChild(QQuickItem, 'notchQueueRequest')
            music.setProperty('view', 1)
            wait(lambda: lyrics.property('fresh'), 'first lyrics loaded')
            music.setProperty('follow', False)
            lyric_list = music.findChild(QQuickItem, 'notchTimedLyrics')
            lyric_list.setProperty('contentY', 120)
            music.setProperty('view', 2)
            wait(lambda: upcoming.property('fresh') and music.findChild(QQuickItem, 'notchQueue'), 'first queue loaded')
            queue_list = music.findChild(QQuickItem, 'notchQueue')
            queue_list.setProperty('contentY', 160)
            for destination in [0, 1, 2, 1, 0, 2]:
                music.setProperty('view', destination)
                if destination: assert music.property('fresh'), 'a visited tab must be ready immediately'
                QTest.qWait(10)
                assert isValid(queue_list) and music.findChild(QQuickItem, 'notchQueue') == queue_list
            assert len(calls()) == 2, calls()
            assert abs(queue_list.property('contentY') - 160) < 1
            assert abs(lyric_list.property('contentY') - 120) < 1

            # Changes to an inactive queue invalidate it without fetching it yet.
            music.setProperty('view', 1)
            upcoming.invalidate(False)
            assert not upcoming.property('fresh') and len(snapshot(upcoming)['queue']) == 20
            QTest.qWait(60); assert len(calls()) == 2
            delay.touch()
            lyrics.invalidate(False)
            wait(lambda: lyrics.property('inFlight'), 'slow lyric request started')
            music.setProperty('view', 2)
            wait(lambda: upcoming.property('fresh'), 'queue loads independently')
            assert lyrics.property('inFlight'), 'queue must finish before slow lyrics'
            assert abs(queue_list.property('contentY') - 160) < 1, 'identical refresh must preserve model and scroll'
            wait(lambda: lyrics.property('fresh'), 'lyrics cached after leaving the tab')
            assert len(calls()) == 4, calls()

            # A response arriving after a track change cannot refill the old cache.
            music.setProperty('view', 1)
            lyrics.invalidate(False)
            wait(lambda: lyrics.property('inFlight'), 'old song in flight')
            player = dbus.SessionBus().get_object('org.mpris.MediaPlayer2.Music', '/org/mpris/MediaPlayer2')
            player.Next(dbus_interface='org.mpris.MediaPlayer2.Player')
            wait(lambda: music.property('trackId') == '/other', 'new song selected')
            assert not snapshot(lyrics) and not snapshot(upcoming), 'old song snapshots must clear'
            wait(lambda: lyrics.property('fresh'), 'new song lyrics')
            assert snapshot(lyrics)['trackId'] == '/other'
            music.setProperty('view', 0)
            before = len(calls()); upcoming.invalidate(False); QTest.qWait(80)
            assert len(calls()) == before, 'small player must not fetch detail data'
            return
        if bridge:
            import dbus.lowlevel
            bus = dbus.SessionBus(private=True)
            bus.request_name('org.monet.SpotifyMedia', dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
            music.setProperty('view', 2)
            QTest.qWait(150)
            epoch = music.property('epoch')
            event = dbus.lowlevel.SignalMessage('/org/monet/SpotifyMedia', 'org.monet.SpotifyMedia', 'Changed')
            event.append('queue', 'spotify:track:example', signature='ss')
            bus.send_message(event); bus.flush()
            wait(lambda: music.property('epoch') > epoch, 'queue signal refreshes the open tab')
            bus.close()
            return
        if queue:
            root = view.rootObject()
            controller = root.findChild(QQuickItem, "queuePlayback")
            bus = dbus.SessionBus()
            name = "org.mpris.MediaPlayer2.Music"
            owner = str(bus.get_name_owner(name))
            player = bus.get_object(name, "/org/mpris/MediaPlayer2")
            def calls():
                return events.read_text().splitlines() if events.exists() else []
            root.setProperty("queueOwner", owner)
            queue_list = root.findChild(QQuickItem, "notchQueue")
            assert queue_list and queue_list.activeFocusOnTab()
            queue_list.forceActiveFocus(Qt.TabFocusReason)
            QTest.keyClick(view, Qt.Key_Down)
            assert queue_list.property("currentIndex") == 1
            QTest.keyClick(view, Qt.Key_Return)
            wait(lambda: calls() == ["Music GoTo /other"], "skip requested without resuming the old song")
            root.choose(owner, "/missing")
            player.Next(dbus_interface="org.mpris.MediaPlayer2.Player")
            wait(lambda: calls() == ["Music GoTo /other", "Music Next", "Music Play"], "resume the chosen track once")
            wait(lambda: not controller.property("busy"), "finished")
            root.choose(owner, "/missing")
            wait(lambda: controller.property("failedOwner") == owner, "unsupported action reported")
            assert calls()[-1] == "Music GoTo /missing"
            # A new process can publish precisely the same service name and track IDs.
            stop(proc)
            wait(lambda: not music.property("trackId"), "old player exited")
            proc = subprocess.Popen([sys.executable, str(ROOT / "tests/fixtures/media-keys-wayland.py"),
                                     "--player", "Music"], start_new_session=True)
            wait(lambda: music.property("trackId") == "/sample", "replacement player")
            assert str(bus.get_name_owner(name)) != owner
            before = calls()
            root.choose(owner, "/other")
            wait(lambda: not controller.property("busy"), "stale queue rejected")
            assert controller.property("failedOwner") == owner and calls() == before
            return
        QTest.mousePress(view, Qt.LeftButton, pos=at(.2))
        QTest.mouseMove(view, at(.6))
        player = dbus.SessionBus().get_object("org.mpris.MediaPlayer2.Music", "/org/mpris/MediaPlayer2")
        player.Next(dbus_interface="org.mpris.MediaPlayer2.Player")
        wait(lambda: music.property("trackId") == "/other", "new track with identical title")
        QTest.mouseRelease(view, Qt.LeftButton, pos=at(.6))
        QTest.qWait(60)
        assert events.read_text().splitlines() == ["Music Next"]
        QTest.mouseClick(view, Qt.LeftButton, pos=at(.6))
        wait(lambda: "Music SetPosition /other " in events.read_text(), "seek current track")
        QTest.keyClick(view, Qt.Key_Home)
        wait(lambda: events.read_text().endswith("Music SetPosition /other 0\n"), "seek to start")
        assert len(events.read_text().splitlines()) == 3
    finally:
        stop(proc)
        view.close()
        app.processEvents()


if __name__ == "__main__" and sys.argv[1:] in (["--fixture"], ["--queue"], ["--bridge"], ["--details"]):
    fixture(sys.argv[1] == "--queue", sys.argv[1] == "--bridge", sys.argv[1] == "--details")
