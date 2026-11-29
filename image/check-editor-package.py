#!/usr/bin/env python3
"""Resolve the shipped editor's QML dependencies without opening a desktop.

Bytecode compilation alone accepts references to absent sibling components.
Load the actual installed entry points with Qt before accepting the image.
No component is instantiated and no session settings are changed.
"""
import os
from pathlib import Path
import tempfile


def main():
    with tempfile.TemporaryDirectory(prefix="monet-editor-package-") as directory:
        os.environ.update(QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=directory,
                          XDG_CACHE_HOME=str(Path(directory) / "cache"))
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlComponent, QQmlEngine

        app = QGuiApplication([])
        engine = QQmlEngine()
        paths = [
            Path("/usr/share/plasma/shells/org.kde.plasma.desktop/contents/configuration/MonetPanelConfiguration.qml"),
            Path("/usr/share/monet/panel/PanelEditorWindow.qml"),
            Path("/usr/share/monet/panel/WidgetEditorWindow.qml"),
        ]
        failures = []
        for path in paths:
            component = QQmlComponent(engine, QUrl.fromLocalFile(str(path)),
                                     QQmlComponent.PreferSynchronous)
            if component.status() != QQmlComponent.Ready:
                failures.append(str(path) + ":\n" + "\n".join(
                    error.toString() for error in component.errors()))
        if failures:
            print("Packaged desktop editor cannot load:\n" + "\n".join(failures))
            return 1
        print(f"Packaged desktop editor: {len(paths)} entry points resolved.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
