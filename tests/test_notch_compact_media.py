"""Exercise the compact notch against a real, isolated MPRIS player."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from tools.test import private_session, stop

ROOT = Path(__file__).resolve().parents[1]
NATIVE = importlib.util.find_spec('PySide6') and importlib.util.find_spec('dbus')


@unittest.skipUnless(NATIVE, 'requires the native Qt/D-Bus test runtime')
class CompactMedia(unittest.TestCase):
    def test_transport_hover_geometry_and_settings(self):
        with private_session() as env:
            env.update(MONET_KEEP_AWAKE_PRIVATE_BUS='1', XDG_SESSION_ID='test-compact-notch')
            result = subprocess.run([sys.executable, '-m', __name__, '--fixture'],
                                    cwd=ROOT, env=env, capture_output=True, text=True, timeout=35)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def fixture():
    import time
    import dbus
    from PySide6.QtCore import QObject, QPointF, Qt, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQuick import QQuickItem, QQuickView
    from PySide6.QtTest import QTest

    # Build the installed package layout without depending on the host's Monet.
    from tests.notch_fixture import system_share
    share = system_share(Path.home() / 'system-share')
    spec = importlib.util.spec_from_file_location('desktop_preview', ROOT / 'tools/install-desktop-preview.py')
    preview = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(preview)
    ui = Path.home() / 'ui'
    for path, (data, _) in preview.notch_plan(share).items():
        marker = '/org.monet.notch/contents/ui/'
        if marker in str(path):
            target = ui / str(path).split(marker, 1)[1]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    app = QGuiApplication([])
    source = Path.home() / 'Compact.qml'
    source.write_text('''import QtQuick
import "ui" as Monet
Item {
    id: fixture; width: 660; height: 440
    function i18n(s) { return s }
    function options(s) { config.values = JSON.parse(s) }
    property int settingsClicks: 0
    Monet.NotchPreviewConfig { id: config; values: ({alerts: false, awake: false, hoverControls: false}) }
    Monet.NotchView {
        id: notch; objectName: "notch"; embedded: true
        configuration: config; compactRepresentationItem: compact.item
    }
    Loader {
        id: compact; objectName: "compact"; x: 20; y: 20
        width: notch.restWidth; height: notch.compactHeight; sourceComponent: notch.compactRepresentation
    }
    Monet.NotchSettingsButton {
        id: settings; x: 20; y: 70
        onClicked: fixture.settingsClicks++
    }
}''')
    view = QQuickView()
    warnings = []
    view.engine().warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    view.setSource(QUrl.fromLocalFile(str(source)))
    assert view.status() == QQuickView.Ready, [e.toString() for e in view.errors()]
    view.show()
    root = view.rootObject()
    notch = root.findChild(QQuickItem, 'notch')
    compact = root.findChild(QQuickItem, 'compact')
    pill = compact.property('item')
    events = Path.home() / 'events'
    # Keep Awake clicks exercise the real observer/service on this private bus.
    bus = dbus.SessionBus()
    manager = dbus.Interface(bus.get_object('org.freedesktop.DBus', '/org/freedesktop/DBus'), 'org.freedesktop.DBus')
    services = Path.home() / 'services'; services.mkdir()
    (services / 'org.monet.KeepAwake.service').write_text(
        f'[D-BUS Service]\nName=org.monet.KeepAwake\nExec={sys.executable} {ROOT}/linux/libexec/monet-keep-awake\n')
    config = Path.home().parent / 'bus.conf'
    config.write_text(config.read_text().replace('</busconfig>', f'<servicedir>{services}</servicedir></busconfig>'))
    manager.ReloadConfig()
    manager.UpdateActivationEnvironment({k: v for k, v in os.environ.items() if k.startswith(('DBUS_', 'XDG_')) or k == 'HOME'})
    fake = subprocess.Popen([sys.executable, str(ROOT / 'tests/fixtures/keep-awake-native.py'), 'fake'],
                            stdout=subprocess.PIPE, text=True, start_new_session=True)
    assert fake.stdout.readline().strip() == 'READY'

    def wait(check, why):
        until = time.monotonic() + 4
        while time.monotonic() < until:
            if check():
                return
            QTest.qWait(20)
        raise AssertionError(why)

    def button(name):
        item = root.findChild(QQuickItem, name)
        assert item and item.isVisible(), name
        return item

    def center(item):
        return item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()

    def click(item):
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, center(item))
        QTest.qWait(50)

    def calls():
        return events.read_text().splitlines() if events.exists() else []

    proc = subprocess.Popen([sys.executable, str(ROOT / 'tests/fixtures/media-keys-wayland.py'), '--player', 'Music'], start_new_session=True)
    try:
        wait(lambda: root.findChild(QQuickItem, 'notchCompactPlay').isVisible(), 'player controls appear without hover')
        play = button('notchCompactPlay')
        previous = button('notchCompactPrevious')
        next_track = button('notchCompactNext')
        assert play.property('text') == 'Play'
        click(play)
        wait(lambda: calls() == ['Music Play'] and play.property('text') == 'Pause', 'play and state update')
        click(play)
        wait(lambda: calls() == ['Music Play', 'Music Pause'] and play.property('text') == 'Play', 'pause and state update')
        click(previous)
        click(next_track)
        wait(lambda: calls() == ['Music Play', 'Music Pause', 'Music Previous', 'Music Next'], 'track controls')
        play.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(view, Qt.Key_Return)
        wait(lambda: calls()[-1] == 'Music Play', 'keyboard playback')
        assert not notch.property('islandOpen'), 'transport clicks must not open the parent notch'

        title = button('notchCompactTitle')
        artwork = button('notchCompactArtwork')
        initial_width = compact.width()
        root.options(json.dumps(dict(compactControls=False, compactTitle=False, compactArtwork=False)))
        wait(lambda: not play.isVisible() and not title.isVisible() and not artwork.isVisible(), 'individual compact choices')
        root.options(json.dumps(dict(compactControls=True, compactTitle=True, compactArtwork=True, awake=True,
                                     closedClock=True, companion=True, companionRest='show', timerPaused=60000)))
        peer = dbus.Interface(bus.get_object('org.mpris.MediaPlayer2.Music', '/org/mpris/MediaPlayer2'), 'org.monet.TestPlayer')
        peer.SetTitle('A very long song title with enough words to fill the whole screen several times over')
        wait(lambda: 'A very long' in title.property('text'), 'updated song title')
        QTest.qWait(120)
        assert compact.width() > initial_width + 100, (compact.width(), initial_width)
        assert title.width() > 0 and title.property('truncated'), 'long title shortens without losing controls'
        awake_button = button('notchCompactAwake')
        timer_button = button('notchCompactTimerAction')
        ordered = [artwork, title, button('notchClosedClock'), button('notchCompactTimer'), previous, play, next_track, awake_button]
        right_edge = 0
        for item in ordered:
            a = item.mapToItem(pill, QPointF(0, 0)); b = item.mapToItem(pill, QPointF(item.width(), item.height()))
            assert right_edge <= a.x() < b.x() <= pill.width(), (item.objectName(), right_edge, a, b, pill.width())
            right_edge = b.x()
        QTest.mouseMove(view, center(awake_button)); QTest.qWait(360)
        assert not pill.property('hoveredForPreview'), 'awake button must not expand the parent'
        click(awake_button)
        wait(lambda: awake_button.property('checked') and awake_button.isEnabled(), 'awake on click')
        assert not notch.property('islandOpen')
        click(awake_button)
        wait(lambda: not awake_button.property('checked') and awake_button.isEnabled(), 'awake off click')
        awake_button.forceActiveFocus(Qt.TabFocusReason); QTest.keyClick(view, Qt.Key_Return)
        wait(lambda: awake_button.property('checked') and awake_button.isEnabled(), 'awake keyboard toggle')
        notch.showPill(); QTest.qWait(80)
        assert notch.property('currentRoute') == 'sections', 'active awake and music still open Home'
        notch.setProperty('islandOpen', False)
        click(awake_button)
        wait(lambda: not awake_button.property('checked'), 'awake released')
        QTest.mouseMove(view, QPointF(600, 400).toPoint()); QTest.qWait(100)
        if os.environ.get('MONET_NOTCH_TEST_SCREENSHOT'):
            path = Path(os.environ['MONET_NOTCH_TEST_SCREENSHOT'])
            view.grabWindow().save(str(path.with_stem(path.stem + '-all-items')))
        peer.SetTitle('Fixture')
        root.options(json.dumps(dict(companion=False, timerPaused=0, closedClock=False, awake=False)))

        # A visible control remains fully inside the compact face.
        for wide in (False, True):
            for clock in (False, True):
                for hover in (False, True):
                    root.options(json.dumps(dict(wide=wide, closedClock=clock, hoverControls=hover, alerts=False, awake=False)))
                    QTest.qWait(80)
                    for item in (previous, play, next_track):
                        a = item.mapToItem(pill, QPointF(0, 0))
                        b = item.mapToItem(pill, QPointF(item.width(), item.height()))
                        assert 0 <= a.x() < b.x() <= pill.width(), (wide, clock, item.objectName(), a, b)
                        assert 0 <= a.y() < b.y() <= notch.property('compactHeight'), (item.objectName(), a, b)
                        assert item.width() >= 32 and item.height() >= 32
                        QTest.mouseMove(view, center(item)); QTest.qWait(360)
                        assert not pill.property('hoveredForPreview'), ('hover must leave transport buttons usable', wide, clock, hover, item.objectName(), item.property('hovered'), center(item))
                    assert not notch.property('islandOpen')
        # A held press at a target's edge survives the complete press animation.
        for item,expected in ((previous,'Music Previous'),(next_track,'Music Next')):
            for dx in (0,item.width()-1):
                point=item.mapToScene(QPointF(dx,item.height()/2)).toPoint()
                before=len(calls())
                QTest.mousePress(view,Qt.LeftButton,Qt.NoModifier,point)
                QTest.qWait(250)
                QTest.mouseRelease(view,Qt.LeftButton,Qt.NoModifier,point)
                wait(lambda:len(calls())==before+1 and calls()[-1]==expected,'edge press must remain inside the target')
        # A timer and companion must not squeeze playback outside the small face.
        for wide in (False, True):
            root.options(json.dumps(dict(wide=wide, companion=True, companionRest='show',
                                         timerPaused=60000, countdown=True, alerts=False, awake=False)))
            QTest.qWait(120)
            assert notch.property('timerStrip')
            for item in (previous, play, next_track):
                a = item.mapToItem(pill, QPointF(0, 0))
                b = item.mapToItem(pill, QPointF(item.width(), item.height()))
                assert 0 <= a.x() < b.x() <= pill.width(), (wide, item.objectName(), a, b)
        root.options(json.dumps(dict(companion=False, timerPaused=0)))
        # A timed or automatic Keep Awake session can coexist with playback.
        root.options(json.dumps(dict(awake=True)))
        QTest.qWait(80)
        awake = next(obj for obj in notch.findChildren(QObject)
                     if obj.metaObject().indexOfProperty('sessionState') >= 0)
        awake.receive(json.dumps(dict(active=True, duration=1800, remaining=1700)))
        wait(lambda: notch.property('awakeStrip'), 'timed awake status while playing')
        assert all(item.isVisible() for item in (previous, play, next_track))
        awake.receive(json.dumps(dict(active=True, duration=0)))
        wait(lambda: not notch.property('awakeStrip'), 'automatic awake status yields to music')
        click(play)
        wait(lambda: notch.property('awakeStrip'), 'automatic awake status while paused')
        root.options(json.dumps(dict(awake=False)))
        settings = button('notchSettingsButton')
        assert settings.property('text') == 'Notch settings'
        assert settings.property('showLabel') and settings.width() >= 80
        click(settings)
        settings.forceActiveFocus(Qt.TabFocusReason)
        QTest.keyClick(view, Qt.Key_Return)
        assert root.property('settingsClicks') == 2
        settings.setProperty('showLabel', False); QTest.qWait(50)
        assert settings.width() == 34
        settings.setProperty('showLabel', True)
        root.options(json.dumps(dict(wide=True, alerts=False, awake=False)))
        QTest.mouseMove(view, QPointF(600, 400).toPoint()); QTest.qWait(250)
        # Optional evidence for local review; the test does not require it.
        if os.environ.get('MONET_NOTCH_TEST_SCREENSHOT'):
            view.grabWindow().save(os.environ['MONET_NOTCH_TEST_SCREENSHOT'])
        stop(proc)
        wait(lambda: not play.isVisible(), 'transport disappears when the player exits')
        proc = subprocess.Popen([sys.executable, str(ROOT / 'tests/fixtures/media-keys-wayland.py'), '--player', 'Monitor'], start_new_session=True)
        wait(lambda: play.isVisible(), 'read-only media source')
        assert not any(item.isEnabled() for item in (previous, play, next_track)), 'unavailable player actions must be disabled'
        settings.setVisible(False)
        compact.setVisible(False)
        for width in (340, 464, 640):
            root.options(json.dumps(dict(expandedWidth=width, alerts=False, awake=False)))
            notch.selectPreview('sections'); QTest.qWait(250)
            header_settings = notch.findChild(QQuickItem, 'notchSettingsButton')
            assert header_settings.isVisible()
            assert header_settings.property('showLabel') == (width >= 440)
            left = header_settings.mapToItem(notch, QPointF(0, 0))
            right = header_settings.mapToItem(notch, QPointF(header_settings.width(), header_settings.height()))
            assert 0 <= left.x() < right.x() <= width, (width, left, right)
            assert 0 <= left.y() < right.y() <= 60, (width, left, right)
            if os.environ.get('MONET_NOTCH_TEST_SCREENSHOT'):
                path = Path(os.environ['MONET_NOTCH_TEST_SCREENSHOT'])
                view.grabWindow().save(str(path.with_stem(path.stem + '-header-' + str(width))))
        assert not [w for w in warnings if any(s in w for s in ('ReferenceError', 'TypeError', 'Binding loop'))], warnings
    finally:
        stop(proc)
        stop(fake)
        view.close()


if __name__ == '__main__':
    if '--fixture' in sys.argv:
        fixture()
    else:
        unittest.main()
