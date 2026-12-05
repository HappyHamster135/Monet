"""Short-lived Files tools; importing this package does not load Qt."""
import json
import sys


def main(args):
    if args in (['navigation-defaults'], ['details-layout']):
        import os
        from pathlib import Path
        from .navigation import details_layout
        details_layout(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')),
                       os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config')), force=args == ['details-layout'])
        return 0
    if args == ['rename-shortcut']:
        from .rename_shortcut import main as edit_shortcut
        return edit_shortcut()
    if args == ['this-pc']:
        from .computer import refresh
        refresh()
        return 0
    if args == ['remove-this-pc']:
        from .computer import location, refresh
        folder = location()
        if folder.is_dir() and not folder.is_symlink():
            refresh(folder, items=())
            if not any(folder.iterdir()):
                folder.rmdir()
        return 0
    if args == ['watch-this-pc']:
        from .computer import watch
        watch()
        return 0
    if not args:
        return 2
    if args[0] == 'preview' and len(args) == 2:
        from .preview import show
        return show(args[1])
    if args[0] == 'preview-hex' and len(args) == 2 and len(args[1]) < 32768:
        from .preview import show
        return show(bytes.fromhex(args[1]).decode())
    if args[0] == '--preview-data' and len(args) == 2:
        from .preview import data
        print(json.dumps(data(args[1]), ensure_ascii=True))
        return 0
    if args[0] in {'transfers', 'stacks-toggle', 'stacks-disable', 'stacks-reconcile'} and len(args) == 1:
        from .desktop import activate
        activate(args[0])
        return 0
    if args[0] in {'stacks-disable', 'stacks-enable'} and len(args) == 2 and args[1].isdigit():
        from .desktop import activate
        activate(args[0], int(args[1]))
        return 0
    if args[0] == 'stacks-list' and len(args) == 2 and args[1] in {'type', 'date'}:
        from .desktop import stacks
        print(json.dumps(stacks(args[1]), ensure_ascii=True))
        return 0
    if args[0] == 'open' and len(args) == 2:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices, QGuiApplication
        app = QGuiApplication(sys.argv[:1])
        return 0 if QDesktopServices.openUrl(QUrl.fromLocalFile(bytes.fromhex(args[1]).decode())) else 1
    return 2
