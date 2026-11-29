"""Sample a known rendered pixel and paste in a private KWin session with wl-clipboard."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.test import stop
from screen_selection_session import run_selection_test
from wayland_pointer import Pointer


def exercise(installed):
    import dbus
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPalette
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit, QWidget
    from tests.test_resume import r

    assert os.environ["WAYLAND_DISPLAY"] == "monet-screen-colors"
    data = Path("/usr/share") if installed else ROOT / "linux/share"
    sys.path.insert(0, str(data / "monet/utilities"))
    from window import Window
    executable = Path("/usr/libexec/monet-utilities") if installed else ROOT / "linux/libexec/monet-utilities"
    app = QApplication([])
    scale = os.environ.get('MONET_SELECTION_SCALE', '1')
    if scale != '1':
        subprocess.run(['kscreen-doctor', 'output.1.scale.' + scale], check=True, capture_output=True, timeout=10)
        QTest.qWait(200)
    def wait(check, why):
        deadline = time.monotonic() + 6
        while not check() and time.monotonic() < deadline:
            QTest.qWait(12)
        assert check(), why

    class SampleWindow(QWidget):
        pattern = False
        left_color = '#e74343'

        def paintEvent(self, event):
            super().paintEvent(event)
            if self.pattern:
                painter = QPainter(self)
                # Asymmetric neighbors expose mirrored/flipped magnifiers. The
                # middle five pixels stay the window color even at 150% scale.
                painter.fillRect(95, 175, 3, 11, QColor(self.left_color))
                painter.fillRect(103, 175, 3, 11, QColor('#32bd63'))
                painter.fillRect(98, 175, 5, 3, QColor('#f3c52b'))
                painter.fillRect(98, 183, 5, 3, QColor('#a842bc'))
                painter.end()

    target = SampleWindow()
    target.setWindowTitle("Monet sample")
    target.setFixedSize(720, 450)
    target.setAutoFillBackground(True)
    palette = target.palette()
    palette.setColor(QPalette.Window, QColor("#336699"))
    target.setPalette(palette)
    editor = QLineEdit(target)
    editor.setGeometry(10, 10, 350, 50)
    target.show()
    QTest.qWait(400)
    geometry = r.kwin_script("reply(rect(windows().find(w=>w.caption==='Monet sample').clientGeometry))")
    pointer = Pointer(Path(os.environ["XDG_RUNTIME_DIR"]) / "monet-screen-colors", version=4)
    bus = dbus.SessionBus()
    effects = bus.get_object("org.kde.KWin", "/Effects")
    # Synthetic jumps between opposite corners would trigger Shake Cursor;
    # its magnified cursor contaminates the native pick's offscreen render.
    # Keep that unrelated effect out of this private color-selection fixture.
    effects.unloadEffect('shakecursor', dbus_interface='org.kde.kwin.Effects')
    preview_build = os.environ.get("MONET_COLOR_PREVIEW_BUILD")
    if preview_build:
        import json
        build = Path(preview_build).resolve()
        loader = Path.home() / 'color-preview-loader/main.qml'
        loader.parent.mkdir()
        loader.write_text('import QtQuick\nimport "' + (build / 'loader').as_uri() + '" as Native\n'
                          'Item { Native.ColorPreviewLoader { pluginRoot: "' + build.as_uri() + '/" } }\n')
        scripting = bus.get_object('org.kde.KWin', '/Scripting')
        ident = scripting.loadDeclarativeScript(str(loader), 'color-preview-test',
                                                dbus_interface='org.kde.kwin.Scripting', signature='ss')
        bus.get_object('org.kde.KWin', '/Scripting/Script' + str(ident)).run(dbus_interface='org.kde.kwin.Script')
        wait(lambda: effects.isEffectLoaded('monetcolorpreview', dbus_interface='org.kde.kwin.Effects'), 'Preview did not load')
        def preview():
            return json.loads(bus.get_object('org.kde.KWin', '/MonetColorPreview').state(dbus_interface='org.monet.ColorPreview'))
    def picking():
        return "colorpicker" in effects.Get("org.kde.kwin.Effects", "activeEffects", dbus_interface=dbus.PROPERTIES_IFACE)

    def sample():
        wait(picking, "KWin did not start sampling")
        pointer.point(geometry["x"] + 100, geometry["y"] + 180)
        if preview_build:
            before = app.clipboard().text()
            wanted = target.palette().color(QPalette.Window).name().upper()
            target.pattern = True
            target.left_color = '#e74343'
            target.update()
            wait(lambda: preview()['color'] == wanted, 'Preview did not match the hovered pixel')
            pointer.point(geometry['x'] + 300, geometry['y'] + 35)
            wait(lambda: preview()['color'] == '#FFFFFF', 'Moving across colors did not update the preview')
            bounds = app.primaryScreen().geometry()
            pointer.point(bounds.right() - 1, bounds.bottom() - 1)
            wait(lambda: preview()['x'] > bounds.width() / 2
                 and preview()['x'] + preview()['width'] <= bounds.right() + 1
                 and preview()['y'] + preview()['height'] <= bounds.bottom() + 1,
                 'Preview extended off screen')
            pointer.point(geometry['x'] + 100, geometry['y'] + 180)
            wait(lambda: preview()['color'] == wanted, 'Moving back did not restore the preview')
            changing = QPalette(target.palette())
            changing.setColor(QPalette.Window, QColor('#A842BC'))
            target.setPalette(changing)
            wait(lambda: preview()['color'] == '#A842BC', 'Stationary pointer preview did not update')
            target.setPalette(palette)
            wait(lambda: preview()['color'] == wanted, 'Preview did not restore after background changed')
            assert app.clipboard().text() == before, 'Hover must not copy a color'
            if os.environ.get('MONET_COLOR_PREVIEW_CAPTURE'):
                # The selected color stays fixed; changing only a neighbor must
                # still regenerate the magnified image.
                QTest.qWait(80)
                target.left_color = '#f45db7'
                target.update()
                QTest.qWait(80)
                card = preview()
                subprocess.run(['spectacle', '--background', '--nonotify', '--fullscreen', '--output',
                                os.environ['MONET_COLOR_PREVIEW_CAPTURE']], check=True, timeout=10)
                shot = QImage(os.environ['MONET_COLOR_PREVIEW_CAPTURE'])
                # QScreen can report the rounded Wayland buffer scale (2) even
                # when the compositor output is 150%. The screenshot is in
                # physical output pixels, so derive that scale explicitly.
                dpr = shot.width() / app.primaryScreen().geometry().width()
                def rendered(x, y):
                    return shot.pixelColor(round((card['x'] + x) * dpr), round((card['y'] + y) * dpr)).name().upper()
                assert rendered(28, 195) == wanted, ('Preview swatch rendered at the wrong scale/position', card, dpr, shot.size(), rendered(28, 195))
                inset, cell = card['gridInset'], card['cellSize']
                for x, y, expected in ((5, 5, wanted), (1, 5, '#F45DB7'), (9, 5, '#32BD63'),
                                       (5, 1, '#F3C52B'), (5, 9, '#A842BC')):
                    assert rendered(inset + (x + .5) * cell, inset + (y + .5) * cell) == expected, ('Incorrect magnified pixel', x, y, expected)
                # Spectacle can restore the pointer using device coordinates;
                # return explicitly to the intended logical test pixel.
                pointer.point(geometry['x'] + 100, geometry['y'] + 180)
        QTest.qWait(40)
        pointer.click()
        wait(lambda: not picking(), "KWin did not finish sampling")
        if preview_build:
            assert not preview()['active'] and not preview()['color']
            count = preview()['samples']
            QTest.qWait(120)
            assert preview()['samples'] == count, 'Inactive picker must not keep sampling'

    def paste(text):
        editor.setFocus()
        editor.clear()
        pointer.key(29, True)
        pointer.key(47, True)
        pointer.key(47, False)
        pointer.key(29, False)
        wait(lambda: editor.text() == text, f"Expected the client to paste {text}")

    def clipboard():
        return subprocess.check_output(["wl-paste", "--no-newline"], text=True, timeout=2)

    external = subprocess.Popen([sys.executable, executable, "color"], start_new_session=True)
    try:
        wait(picking, "Desktop action did not start")
        assert r.kwin_script("reply(windows().map(w=>w.caption))") == ["Monet sample"]
        sample()
        wait(lambda: app.clipboard().text() == "#336699", "First sample missing")
        paste("#336699")
        receiver = bus.get_object("org.monet.Utilities", "/Utilities")
        receiver.OpenTool("color", "", dbus_interface="org.monet.Utilities")
        wait(picking, "Tool search did not start the picker")
        pointer.key(1, True)
        pointer.key(1, False)
        wait(lambda: not picking(), "Escape did not cancel")
        if preview_build:
            assert not preview()['active'] and not preview()['color']
        paste("#336699")
        external.terminate()
        external.wait(timeout=3)
        paste("#336699")
    finally:
        if external.poll() is None:
            stop(external)

    catalog = Window("/usr/libexec")
    catalog.Open(["tools"])
    QTest.qWait(280)
    catalog.run_tool("color")
    assert not catalog.isVisible()
    sample()
    page = catalog.pages["color"]
    wait(lambda: catalog.isVisible() and not page.busy, "Catalog did not restore after sampling")
    assert catalog.stack.currentWidget() is page and page.value.text() == "#336699"
    for form, value in (("rgb", "rgb(51, 102, 153)"), ("hsl", "hsl(210, 50%, 40%)"),
                        ("bare", "336699"), ("swiftui", "Color(red: 0.2, green: 0.4, blue: 0.6)")):
        page.format.setCurrentIndex(page.format.findData(form))
        page.copy_button.click()
        wait(lambda: not page.busy, "Copy did not complete")
        assert page.value.text() == clipboard() == value

    catalog.hide()
    catalog.Open(["quick-panel"])
    panel = catalog.quick_panel
    panel.grid.setCurrentRow(panel.keys.index("color"))
    QTest.keyClick(panel.grid, Qt.Key_Return)
    sample()
    wait(lambda: not page.busy, "Favorite did not complete")
    assert not panel.isVisible() and not catalog.isVisible()
    assert clipboard() == value, (clipboard(), value)

    palette.setColor(QPalette.Window, QColor("#cc6633"))
    target.setPalette(palette)
    QTest.qWait(100)
    restarted = subprocess.Popen([sys.executable, executable, "color"], start_new_session=True)
    try:
        sample()
        wait(lambda: clipboard() == "Color(red: 0.8, green: 0.4, blue: 0.2)", "Format did not persist")
    finally:
        stop(restarted)
    (Path.home() / "passed").touch()
    print("Verified screenshot sampling, paste after exit, Escape, catalog, favorites and saved formats.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        exercise(args.installed)
    else:
        run_selection_test(Path(__file__), args.installed, "monet-screen-colors")
