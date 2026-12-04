#!/usr/bin/python3
"""Prepare a reversible Spotify appearance trial from its installed Flatpak.

No application binaries, preferences, credentials or system files are changed.
Resources are copied locally. --install-default adds a user-level Spotify launcher.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THEME = ROOT / 'linux/share/monet/spotify'
SLOTS = {'NAV': 'global-nav', 'LIBRARY': 'left-sidebar', 'MAIN': 'main-view',
         'SIDEBAR': 'right-sidebar', 'PLAYER': 'now-playing-bar'}
REBUILD_FILES = (
    'tools/prepare-spotify-theme.py',
    'linux/libexec/monet-spotify-preview',
    'linux/share/monet/spotify/theme.css.in',
    'linux/share/monet/spotify/theme.js',
    'linux/share/monet/spotify/home.js',
    'linux/share/monet/spotify/performance.js',
    'linux/share/monet/spotify/personal-cache.js',
    'linux/share/monet/spotify/lyrics.js',
    'linux/share/monet/spotify/notch-media.js',
    'linux/share/monet/spotify/notch_media.py',
    'linux/share/monet/spotify/native.py',
    'linux/share/monet/spotify/genius.py',
    'linux/share/fonts/monet/Fraunces72ptSuperSoft-Regular.ttf',
    'linux/share/monet/zen/mist.jpg',
    'linux/share/monet/zen/smoke.jpg',
)


def source_revision():
    digest = hashlib.sha256()
    for name in REBUILD_FILES:
        digest.update(name.encode() + b'\0')
        digest.update((ROOT / name).read_bytes())
    return digest.hexdigest()


def bundle_source(destination):
    """Ship the complete rebuild inputs without requiring Spotify at build time."""
    for relative in REBUILD_FILES:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / relative).resolve() != target.resolve():
            shutil.copyfile(ROOT / relative, target)
    (destination / 'revision').write_text(source_revision() + '\n')


def bindings(styles):
    """Resolve versioned class names by their existing grid responsibilities."""
    rules = re.findall(r'([^{}]+)\{([^{}]*)\}', styles)
    found = {}
    for slot, area in SLOTS.items():
        selectors = []
        for selector, body in rules:
            if re.search(r'(?:^|;)grid-area:' + area + r'(?:;|$)', body):
                # Do not capture state-dependent cinema/transition selectors.
                selectors.extend(s.strip() for s in selector.split(',')
                                 if re.fullmatch(r'\.[A-Za-z_][A-Za-z0-9_-]*', s.strip()))
        if not selectors:
            raise ValueError('Spotify layout changed: cannot identify ' + area)
        found[slot] = ', '.join(dict.fromkeys(selectors))
    shells = [selector for selector, body in rules
              if re.fullmatch(r'\.[A-Za-z_][A-Za-z0-9_-]*', selector)
              and 'grid-template:' in body and 'now-playing-bar' in body and 'left-sidebar' in body]
    if len(shells) != 1:
        raise ValueError('Spotify layout changed: cannot identify the main grid')
    found['SHELL'] = shells[0]
    return found


def compile_css(styles):
    css = (THEME / 'theme.css.in').read_text()
    for slot, selectors in bindings(styles).items():
        css = css.replace('@' + slot + '@', selectors)
    if re.search(r'@[A-Z]+@', css):
        raise ValueError('Unresolved theme slot')
    return css


def extract(archive, destination):
    with zipfile.ZipFile(archive) as source:
        for member in source.infolist():
            path = Path(member.filename)
            if path.is_absolute() or '..' in path.parts or member.external_attr >> 16 & 0o170000 == 0o120000:
                raise ValueError('Unsafe Spotify resource path')
        source.extractall(destination)


def prepare_home(page):
    """Use the native feed's existing limit point, leaving its renderers intact.

    Fail open on a new Spotify bundle: unknown code remains byte-for-byte native.
    The guards deliberately identify the complete supported lazy-shelf hook.
    """
    start = 'k=(()=>{var e,t;let a=(e=(0,t6.J)()'
    end = ',T=k?b.slice(0,k):b'
    patched = []
    for path in page.glob('*.js'):
        text = path.read_text()
        if text.count(start) != 1 or text.count(end) != 1:
            continue
        begin, finish = text.index(start), text.index(end)
        original = text[begin + 2:finish]
        if finish <= begin or 'dwp-lazy-shelves-error' not in original or '3e3' not in original:
            continue
        text = text[:begin] + 'k=window.MonetHome?window.MonetHome.useLimit(n,b.length,t):' + original + text[finish:]
        path.write_text(text)
        patched.append(path.name)
    return patched


def prepare_home_subfeed(page):
    """Do not mistake an empty leading shelf for an entirely empty category.

    Audiobooks can begin with an empty recent-listening shelf followed by a
    populated catalogue. Keep Spotify's empty state only when every shelf is
    explicitly empty, preserving its native cards, navigation and loading UI.
    As with the shelf limiter, leave unfamiliar bundles untouched.
    """
    path = page / 'home-subfeed.js'
    if not path.is_file():
        return []
    text = path.read_text()
    condition = 'f[0]?.sectionItems?.items?.length===0?'
    guards = ('let f=g.sectionContainer.sections.items;',
              'g?.__typename!=="HomeResponsePayload"',
              'container:g.sectionContainer,greeting:null,showDsaMessage:!1,enableFeedBaseline:!0')
    if text.count(condition) != 1 or any(text.count(guard) != 1 for guard in guards):
        return []
    path.write_text(text.replace(condition,
                                'f.every(e=>e?.sectionItems?.items?.length===0)?', 1))
    return [path.name]


def prepare(output, installation):
    installation = installation.resolve()
    apps = installation / 'files/extra/share/spotify/Apps'
    with zipfile.ZipFile(apps / 'xpui.spa') as z:
        css = compile_css(z.read('xpui-snapshot.css').decode())
        index = z.read('index.html').decode()
    if index.count('</head>') != 1:
        raise ValueError('Spotify entry point changed')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.monet-spotify-', dir=output.parent) as temporary:
        stage = Path(temporary)
        for name in ('login', 'xpui'):
            extract(apps / (name + '.spa'), stage / name)
        home_patches = prepare_home(stage / 'xpui')
        subfeed_patches = prepare_home_subfeed(stage / 'xpui')
        for name in ('xpui', 'login'):
            page = stage / name
            index = (page / 'index.html').read_text()
            if index.count('</head>') != 1:
                raise ValueError('Spotify entry point changed: ' + name)
            (page / 'index.html').write_text(index.replace('</head>',
                '<link rel="stylesheet" href="/monet.css"><script src="/monet-performance.js"></script><script src="/monet-home.js"></script><script src="/monet-personal-cache.js"></script><script src="/monet-lyrics.js"></script><script src="/monet-notch-media.js"></script><script src="/monet-theme.js"></script></head>'))
            (page / 'monet.css').write_text(css)
            shutil.copyfile(THEME / 'theme.js', page / 'monet-theme.js')
            shutil.copyfile(THEME / 'home.js', page / 'monet-home.js')
            shutil.copyfile(THEME / 'performance.js', page / 'monet-performance.js')
            shutil.copyfile(THEME / 'personal-cache.js', page / 'monet-personal-cache.js')
            shutil.copyfile(THEME / 'lyrics.js', page / 'monet-lyrics.js')
            shutil.copyfile(THEME / 'notch-media.js', page / 'monet-notch-media.js')
            shutil.copyfile(ROOT / 'linux/share/fonts/monet/Fraunces72ptSuperSoft-Regular.ttf', page / 'monet-fraunces.ttf')
            for light in ('mist', 'smoke'):
                shutil.copyfile(ROOT / f'linux/share/monet/zen/{light}.jpg', page / f'monet-{light}.jpg')
        manifest = {'spotifyCommit': installation.name, 'sourceRevision': source_revision(),
                    'source': str(apps / 'xpui.spa'),
                    'sourceSha256': hashlib.sha256((apps / 'xpui.spa').read_bytes()).hexdigest(),
                    'slots': bindings((stage / 'xpui/xpui-snapshot.css').read_text()),
                    'state': 'appearance-trial', 'progressiveHome': home_patches,
                    'homeSubfeedEmptyState': subfeed_patches}
        (stage / 'monet-theme.json').write_text(json.dumps(manifest, indent=2) + '\n')
        # The output is explicitly a generated trial directory; refuse to
        # overwrite other content, and leave its previous version recoverable.
        if output.exists():
            if not (output / 'monet-theme.json').is_file():
                raise ValueError('Output already exists and is not a Monet theme trial')
            backup = output.with_name(output.name + '.previous')
            if backup.exists():
                if not (backup / 'monet-theme.json').is_file():
                    raise ValueError('Unrecognized backup directory')
                shutil.rmtree(backup)
            output.rename(backup)
        stage.rename(output)
    return manifest


def install_launchers(home, default=False):
    launcher = home / '.local/bin/monet-spotify-preview'
    launcher.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'linux/libexec/monet-spotify-preview', launcher)
    launcher.chmod(0o755)
    native = home / '.local/lib/monet/spotify/native.py'
    native.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(THEME / 'native.py', native)
    shutil.copyfile(THEME / 'genius.py', native.with_name('genius.py'))
    shutil.copyfile(THEME / 'notch_media.py', native.with_name('notch_media.py'))
    # Keep everything needed to recompile against a later Flatpak deployment.
    # Launching Spotify must not depend on this checkout still being present.
    source = native.parent / 'source'
    bundle_source(source)
    applications = home / '.local/share/applications'
    applications.mkdir(parents=True, exist_ok=True)
    executable = str(launcher)
    for character in ('\\', '"', '`', '$'):
        executable = executable.replace(character, '\\' + character)
    common = ('Comment=Music with Monet’s glass appearance\nIcon=com.spotify.Client\n'
        f'Exec="{executable}" %U\nTerminal=false\nCategories=AudioVideo;Audio;Player;\n'
        'StartupWMClass=spotify\nMimeType=x-scheme-handler/spotify;\n'
        'X-GNOME-UsesNotifications=true\nX-Flatpak=com.spotify.Client\n'
        'X-Monet-Spotify=true\nActions=Original;\n\n[Desktop Action Original]\n'
        f'Name=Open original Spotify\nExec="{executable}" --original\n')
    preview = applications / 'org.monet.SpotifyPreview.desktop'
    # Keep old pins launchable without competing with the normal Spotify entry
    # for window identity or Spotify links when Monet is the default appearance.
    preview_common = ''.join(line for line in common.splitlines(keepends=True)
                             if not line.startswith(('StartupWMClass=', 'MimeType=', 'X-Flatpak='))) if default else common
    preview.write_text('[Desktop Entry]\nType=Application\nName=Spotify (Monet preview)\n'
                       + ('NoDisplay=true\n' if default else '') + preview_common)
    if default:
        desktop = applications / 'com.spotify.Client.desktop'
        backup = desktop.with_suffix('.desktop.before-monet')
        if desktop.exists() and 'X-Monet-Spotify=true' not in desktop.read_text() and not backup.exists():
            shutil.copy2(desktop, backup)
        desktop.write_text('[Desktop Entry]\nType=Application\nName=Spotify\n' + common)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--bundle-source', type=Path, help='Package offline rebuild sources for a Monet update')
    parser.add_argument('--install-launcher', action='store_true', help='Integrate an installed Spotify without launching it')
    parser.add_argument('--install-preview', action='store_true',
                        help='Add Spotify (Monet preview) to this user’s applications')
    parser.add_argument('--install-default', action='store_true',
                        help='Use Monet styling from the normal Spotify icon, retaining an Original action')
    args = parser.parse_args()
    if args.bundle_source:
        bundle_source(args.bundle_source)
        return
    if args.install_launcher:
        if subprocess.run(['flatpak', 'info', 'com.spotify.Client'], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0:
            install_launchers(Path.home(), default=True)
        return
    if not args.output:
        parser.error('--output is required when preparing Spotify')
    expected = Path.home() / '.var/app/com.spotify.Client/data/monet/spotify/theme/Apps'
    if (args.install_preview or args.install_default) and args.output.resolve() != expected:
        parser.error('Installing a launcher requires --output ' + str(expected))
    installation = Path(subprocess.check_output(
        ['flatpak', 'info', '--show-location', 'com.spotify.Client'], text=True).strip())
    manifest = prepare(args.output.resolve(), installation)
    if args.install_preview or args.install_default:
        install_launchers(Path.home(), default=args.install_default)
    print(json.dumps({'prepared': str(args.output.resolve()), 'spotifyCommit': manifest['spotifyCommit']}, indent=2))


if __name__ == '__main__':
    main()
