"""Consistent Downloads bookmarks and a readable native Files layout."""
import html
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET


def downloads_bookmarks(text, target):
    """Change only KDE's built-in download bookmark; retain labels and metadata."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError('Unreadable Places file') from error
    bookmarks = root.findall('bookmark')
    matches = list(re.finditer(r'<bookmark\b[^>]*>.*?</bookmark>', text, re.S))
    if len(matches) != len(bookmarks):
        raise ValueError('Unsupported Places structure')
    edits = []
    for element, match in zip(bookmarks, matches):
        metadata = element.findall('./info/metadata')
        system = any(meta.get('owner') == 'http://www.kde.org' and meta.findtext('isSystemItem') == 'true' for meta in metadata)
        icons = [item.get('name') for meta in metadata for item in meta if item.tag.endswith('}icon')]
        if not system or not set(icons).intersection(('folder-download', 'folder-downloads', 'folder-download-symbolic')):
            continue
        if element.get('href') == target.as_uri():
            continue
        opening = re.match(r'<bookmark\b[^>]*>', match[0])[0]
        link = re.search(r'\bhref=("[^"]*"|\x27[^\x27]*\x27)', opening)
        if not link:
            raise ValueError('Download bookmark has no location')
        edits.append((match.start() + link.start(1), match.start() + link.end(1),
                      '"' + html.escape(target.as_uri(), quote=True) + '"'))
    for start, end, value in reversed(edits):
        text = text[:start] + value + text[end:]
    return text


def repair_downloads(places, target):
    places, target = Path(places), Path(target)
    if not places.exists():
        return False  # KDE creates its own initial list.
    if not target.is_absolute() or places.is_symlink():
        raise ValueError('Invalid Places path')
    for _ in range(3):
        with os.fdopen(os.open(places, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
                raise ValueError('Unsupported Places file')
            original = stream.read(1024 * 1024 + 1)
        updated = downloads_bookmarks(original.decode('utf-8'), target).encode('utf-8')
        if updated == original:
            return False
        fd, temporary = tempfile.mkstemp(prefix='.monet-places-', dir=places.parent)
        try:
            with os.fdopen(fd, 'wb') as output:
                os.fchmod(output.fileno(), stat.S_IMODE(info.st_mode))
                output.write(updated); output.flush(); os.fsync(output.fileno())
            if places.read_bytes() != original:
                continue  # KDE may have saved another bookmark during our read.
            os.replace(temporary, places)
            return True
        finally:
            Path(temporary).unlink(missing_ok=True)
    raise OSError('Places changed while updating Downloads; retry')


def details_layout(data, config, force=False):
    """Seed the native global view; an explicit preset can replace that view."""
    view = Path(data) / 'dolphin/view_properties/global/.directory'
    existing = view.exists()
    try:
        existing = existing or bool(os.getxattr(view.parent, 'user.kde.fm.viewproperties#1'))
    except OSError:
        pass
    if existing and not force:
        return False
    view.parent.mkdir(parents=True, exist_ok=True)
    # The enum and role names are Dolphin's own schema, not translated labels.
    settings = {'Version': '4', 'ViewMode': '1', 'PreviewsShown': 'false', 'GroupedSorting': 'false',
                'SortRole': 'text', 'SortOrder': '0', 'SortFoldersFirst': 'true',
                'VisibleRoles': 'Details_text,Details_size,Details_type,Details_modificationtime,CustomizedDetails'}
    # Stage the whole config before publishing it, including unrelated metadata.
    # Dolphin migrates this group into its xattr on the next save.
    fd, temporary = tempfile.mkstemp(prefix='.monet-view-', dir=view.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            if view.exists():
                output.write(view.read_bytes())
        for key, value in settings.items():
            subprocess.run(['kwriteconfig6', '--file', temporary, '--group', 'Dolphin', '--key', key, value], check=True, timeout=10)
        os.replace(temporary, view)
    finally:
        Path(temporary).unlink(missing_ok=True)
    if force:
        for group, key, value in [('General', 'GlobalViewProps', 'true'), ('General', 'ShowFullPath', 'false'),
                                  ('DetailsMode', 'IconSize', '22'), ('DetailsMode', 'ExpandableFolders', 'false')]:
            subprocess.run(['kwriteconfig6', '--file', str(Path(config) / 'dolphinrc'), '--group', group, '--key', key, value], check=True, timeout=10)
    return True
