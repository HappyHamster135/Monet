"""Desktop actions and clipboard/file transformations, independent of the interface."""
import json
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from gettext import translation
from pathlib import Path
from links import clean_url

tr = translation("monet", localedir=str(Path(__file__).resolve().parents[2] / "locale"), fallback=True).gettext

def N_(text):
    """Mark the English search name for translation at display time."""
    return text


@dataclass(frozen=True)
class Action:
    source_name: str
    group: str
    icon: str
    command: tuple = ()

    @property
    def name(self):
        return tr(self.source_name)

DIRECT_ACTIONS = {
    "switch-appearance": Action(N_("Switch light or dark appearance"), "Desktop theme dark mode light mode Mist Smoke", "preferences-desktop-theme"),
    "automatic-appearance": Action(N_("Follow automatic appearance"), "Desktop theme follow the hours Mist Smoke schedule", "weather-clear-night"),
    "keyboard-light": Action(N_("Toggle keyboard backlight"), "Keyboard brightness lighting on off", "input-keyboard"),
    "empty-trash": Action(N_("Empty Trash…"), "Files permanently delete rubbish bin", "user-trash-full"),
    "lock-screen": Action(N_("Lock screen"), "Session privacy security", "system-lock-screen"),
    "display-off": Action(N_("Turn off displays"), "Screen monitor power off", "video-display"),
}

ACTIONS = {
    **DIRECT_ACTIONS,
    "notch-settings": Action(N_("Notch & Tools settings"), "Desktop notch island favorites radial menu preferences", "configure"),
    "text-tools": Action(N_("Text tools"), "Writing uppercase lowercase trim lines word count", "format-text-uppercase"),
    "color-tools": Action(N_("Color palette"), "Capture colors HEX RGB HSL CSS palette", "color-picker"),
    "command-bar": Action(N_("Command Bar"), "Search apps windows files calculator units snippets clipboard emoji app menus commands", "system-search", ("krunner",)),
    "emoji": Action(N_("Find an emoji"), "Search emoji smiley symbols copy", "face-smile", ("krunner", "--runner", "monet-utilities", "emoji: ")),
    "calendars": Action(N_("Notch calendars"), "Calendar subscriptions and appointments", "view-calendar"),
    "shelf": Action(N_("File shelf"), "Files", "folder-favorites"),
    "downloads": Action(N_("Watch downloads"), "Files", "folder-download"),
    "notes": Action(N_("Scratchpad"), "Writing notes pads Markdown", "accessories-text-editor"),
    "scripts": Action(N_("Saved scripts"), "Desktop command bar executable script run preview output", "text-x-script"),
    "snippets": Action(N_("Text snippets"), "Writing", "edit-paste"),
    "clipboard": Action(N_("Clipboard history"), "Writing", "edit-paste", ("qdbus-qt6", "org.kde.klipper", "/klipper", "org.kde.klipper.klipper.showKlipperPopupMenu")),
    "extra-clicks": Action(N_("Extra click filter"), "Mouse buttons double repeat bounce primary secondary middle", "input-mouse"),
    "wheel-scrolling": Action(N_("Mouse wheel scrolling"), "Input mouse smooth linear horizontal sideways scroll", "input-mouse"),
    "quit-on-close": Action(N_("Quit on last window"), "Close last window background apps tray quit application", "application-exit"),
    "quit-protection": Action(N_("Quit and close protection"), "Input keyboard shortcut Ctrl+Q Ctrl+W", "preferences-desktop-keyboard"),
    "paste-shortcut": Action(N_("Paste as plain text shortcut"), "Writing", "edit-paste", ("kcmshell6", "kcm_keys")),
    "plain": Action(N_("Copy as plain text"), "Writing", "edit-copy"),
    "clipboard-expiry": Action(N_("Automatically clear clipboard"), "Writing clipboard timer lock sleep privacy history", "edit-clear"),
    "link-settings": Action(N_("Copied link settings"), "Writing clean URL tracking parameters website rules preview", "preferences-system"),
    "clean": Action(N_("Clean a copied link"), "Writing", "edit-clear"),
    "color": Action(N_("Pick a screen color"), "Capture", "color-picker"),
    "screenshot": Action(N_("Screenshot and annotate"), "Capture", "spectacle", ("spectacle", "-r")),
    "ocr": Action(N_("Read text or a QR code from the screen"), "Capture copy OCR screenshot barcode clipboard", "edit-select-text"),
    "record": Action(N_("Record a screen region"), "Capture", "media-record"),
    "recordings": Action(N_("Screen recorder and editor"), "Capture video trim crop MP4 GIF", "video-x-generic"),
    "camera": Action(N_("Camera mirror"), "Capture", "camera-web"),
    "watch": Action(N_("Watch a window"), "Capture", "video-display"),
    "compress": Action(N_("Compress media"), "Files images pictures photos videos GIF JPEG WebP HEIC PDF PNG MP4 size convert compression batch rename filename pattern presets watermark resize dimensions", "media-optical"),
    "trash": Action(N_("Open Trash"), "Files", "user-trash", ("dolphin", "trash:/")),
    "rename-shortcut": Action(N_("Rename shortcut in Files"), "Files keyboard shortcut key binding F2 rename selected item file folder", "preferences-desktop-keyboard", ("monet-files", "rename-shortcut")),
    "files": Action(N_("Browse and rename files"), "Files", "system-file-manager", ("dolphin",)),
    "storage": Action(N_("Review storage and unused files"), "Files", "drive-harddisk", ("@monet-settings", "storage")),
    "appimage": Action(N_("Install AppImage"), "Files downloaded application installer portable app", "system-software-install",
                      ("@monet-files-tools", "install-appimage")),
    "apps": Action(N_("Manage and uninstall apps"), "Files", "applications-all", ("@monet-games", "--apps")),
    "updates": Action(N_("System updates"), "System", "system-software-update", ("@monet-settings", "updates")),
    "homebrew": Action(N_("Homebrew packages"), "System brew formulae casks install uninstall upgrade updates package manager", "applications-other"),
    "store": Action(N_("App store and updates"), "System", "system-software-install", ("@monet-store",)),
    "wallpaper": Action(N_("Choose wallpaper"), "Display desktop backgrounds gallery collection pictures folders", "preferences-desktop-wallpaper"),
    "display": Action(N_("Brightness, displays and HDR"), "Display", "video-display", ("@monet-settings", "display")),
    "power": Action(N_("Power and battery"), "System", "battery", ("@monet-settings", "power")),
    "awake": Action(N_("Keep awake"), "Display", "preferences-system-power-management"),
    "lock": Action(N_("Cleaning mode"), "Display keyboard mouse lock screen cleaning", "input-keyboard"),
    "mouse": Action(N_("Mouse buttons, scroll direction and acceleration"), "Input", "input-mouse", ("kcmshell6", "kcm_mouse")),
    "touchpad": Action(N_("Trackpad clicks and gestures"), "Input touchpad three finger middle click tap test", "input-touchpad", ("@monet-settings", "input#touchpad-clicks")),
    "window-switcher": Action(N_("Window switcher"), "Alt Tab applications windows search display monitor previews compact icons", "preferences-system-windows"),
    "windows": Action(N_("Window focus and click behavior"), "Input focus follows mouse pointer inactive window first click", "preferences-system-windows", ("@monet-settings", "input#window-focus")),
    "remap": Action(N_("Remap mouse buttons, scroll modifiers and keys"), "Input", "input-keyboard", ("input-remapper-gtk",)),
    "shortcuts": Action(N_("Keyboard shortcuts"), "Input", "input-keyboard", ("kcmshell6", "kcm_keys")),
    "debounce": Action(N_("Keyboard bounce and sticky keys"), "Input", "preferences-desktop-accessibility", ("kcmshell6", "kcm_access")),
    "mixer": Action(N_("Volume mixer"), "Sound volume pin mute app audio output", "audio-volume-high", ("@monet-settings", "sound#mixer")),
    "sound": Action(N_("Sound settings…"), "Sound speakers headphones microphone", "audio-volume-high", ("@monet-settings", "sound")),
    "media-keys": Action(N_("Media keys"), "Sound music playback keyboard player play pause shortcuts", "media-playback-start"),
    "output-order": Action(N_("Preferred sound output order"), "Sound headphones speakers automatic device priority unplug disconnect volume limit", "audio-card", ("@monet-settings", "sound#output-order")),
    "output": Action(N_("Cycle sound output"), "Sound", "audio-card"),
    "mic": Action(N_("Mute or unmute microphone"), "Sound", "audio-input-microphone", ("wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle")),
    "media": Action(N_("Player queue and lyrics"), "Sound", "view-media-playlist"),
    "notifications": Action(N_("Notification settings"), "Desktop", "preferences-desktop-notification", ("@monet-settings", "notifications")),
    "theme": Action(N_("Light and wallpaper settings"), "Desktop", "preferences-desktop-theme", ("@monet-settings", "light")),
    "agents": Action(N_("AI session usage"), "System Codex account limits resets allowance Claude Copilot OpenCode tokens", "utilities-terminal"),
    "process-control": Action(N_("End or restart a process"), "System process tree PID force quit", "system-run"),
    "ports": Action(N_("Listening ports"), "System TCP UDP network process tree search quit", "network-wired"),
    "processes": Action(N_("Processes and system monitors"), "System", "utilities-system-monitor", ("plasma-systemmonitor",)),
    "network": Action(N_("Network activity"), "Network live traffic internet speed test latency download upload connection interface IP addresses bandwidth", "network-wired"),
    "monitor-alerts": Action(N_("System alerts"), "System monitor notifications CPU memory pressure temperature battery disk space thresholds", "preferences-desktop-notification"),
    "fans": Action(N_("Fan speeds and supported controllers"), "System cooling RPM manual temperature curves PWM", "preferences-system-power-management"),
    "devices": Action(N_("USB devices and fan sensors"), "System", "computer"),
    "bluetooth": Action(N_("Bluetooth accessories"), "System", "preferences-system-bluetooth", ("@monet-settings", "bluetooth")),
    "quick-panel": Action(N_("Quick Panel"), "Favorite tools floating launcher grid", "view-grid"),
    "wheel-settings": Action(N_("Customize wheels"), "Desktop radial menu profile shortcut application file submenu favorites", "preferences-desktop"),
    "wheel": Action(N_("Radial menu"), "Desktop favorite actions wheel shortcuts", "view-more"),
}
SEARCH_HINTS = {
    "command-bar": N_("Search apps and files, or type menu: for commands in the active app"),
    "scripts": N_("Type script: and a name to run a saved script"),
    "snippets": N_("Type snippet: and a name to copy a saved snippet"),
    "clipboard": N_("Type clip: and a few words to find copied text"),
    "emoji": N_("Type emoji: and a name to copy an emoji"),
}

# Use the same catalog metadata and preference store as search and the Quick Panel.
CATEGORIES = (
    ("all", N_("All tools"), "view-grid"),
    ("favorites", N_("Favorites"), "rating"),
    ("Files", N_("Files"), "folder"),
    ("Writing", N_("Writing"), "document-edit"),
    ("Input", N_("Mouse and keyboard"), "input-keyboard"),
    ("Sound", N_("Sound"), "audio-volume-high"),
    ("Capture", N_("Capture"), "camera-photo"),
    ("Display", N_("Display"), "video-display"),
    ("System", N_("System"), "utilities-system-monitor"),
    ("Desktop", N_("Desktop"), "user-desktop"),
)


GROUP_ALIASES = {
    "Alt": "Desktop", "Calendar": "Desktop", "Close": "Desktop", "Favorite": "Desktop",
    "Keyboard": "Display", "Mouse": "Input", "Network": "System", "Screen": "Display",
    "Search": "Desktop",
    "Session": "System",
}


def category_for(key, action):
    if key == "emoji":
        return "Writing"
    group = action.group.split()[0]
    return GROUP_ALIASES.get(group, group)


# Quick actions complement the notch's existing pages. Explicit saved favorites
# remain authoritative, including a deliberately empty selection.
DEFAULT_FAVORITES = ["screenshot", "record", "ocr", "color", "plain", "clean",
                     "emoji", "snippets", "compress", "mic", "output", "lock"]


def stored(settings, key, default):
    try:
        value = json.loads(settings.value(key, "null"))
        return value if isinstance(value, type(default)) else default
    except (ValueError, TypeError):
        return default

def preferences(settings):
    favorites = stored(settings, "favorites", DEFAULT_FAVORITES)
    hidden = stored(settings, "hidden", [])
    return ([key for key in favorites if isinstance(key, str) and key in ACTIONS],
            [key for key in hidden if isinstance(key, str) and key in ACTIONS])


def words(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in folded if not unicodedata.combining(c)).split())


@lru_cache(maxsize=len(ACTIONS))
def search_terms(key):
    action = ACTIONS[key]
    title = words(action.name)
    return title, title + " " + words(action.source_name + " " + key + " " + action.group)


def find_tools(query, favorites, hidden):
    """Rank visible actions consistently in Utilities and desktop search."""
    query = words(query[:256])
    tokens = query.split()
    ranked = []
    favorite_bonus = {key: .02 - i * .001 for i, key in enumerate(favorites[:8])}
    for key in dict.fromkeys([*favorites, *ACTIONS]):
        if key not in ACTIONS or key in hidden:
            continue
        title, terms = search_terms(key)
        if not all(token in terms for token in tokens):
            continue
        if not query:
            score = 0.30
        elif title == query:
            score = 0.95
        elif title.startswith(query):
            score = 0.88
        elif all(token in title for token in tokens):
            score = 0.76
        else:
            score = 0.53
        ranked.append((key, score + favorite_bonus.get(key, 0)))
    return sorted(ranked, key=lambda match: -match[1])

# Full applications open in normal windows, never in the inline notch host.
FULL_APPLICATIONS = {"files", "trash", "appimage", "apps", "homebrew", "store", "updates", "storage",
                     "processes", "remap", "shortcuts", "paste-shortcut", "rename-shortcut", "debounce",
                     "quick-panel", "empty-trash"}
COMPACT_SETTINGS = {"display", "power", "sound", "output-order", "mouse", "touchpad", "windows",
                    "notifications", "theme", "bluetooth", "devices", "screenshot", "color", "ocr", "watch"}
# These tools act immediately or intentionally take input on the desktop.
# Only explicit clicks may run them. Traversing page history must be passive.
NOTCH_PAGES = {"snippets", "emoji", "plain", "clean", "record", "recordings", "lock", "text-tools", "color-tools"}
DESKTOP_TOOLS = ({*DIRECT_ACTIONS, "color", "ocr", "watch", "camera", "lock", "wheel", "output", "quick-panel", "notch-settings",
                  *(key for key, action in ACTIONS.items() if action.command)} - NOTCH_PAGES - COMPACT_SETTINGS)


def notch_shortcuts():
    """One allowlisted catalog for the editor, saved rails and live shortcuts."""
    pages = [
        ("controls", N_("Controls"), "configure", "", ""),
        ("mixer", N_("Volume mixer"), "audio-volume-high", "mixer", "music"),
        ("files", N_("File shelf"), "folder-open", "shelf", ""),
        ("music", N_("Music"), "media-playback-start", "", "music"),
        ("activity", N_("Activity"), "view-history", "", "activity"),
        ("time", N_("Time"), "chronometer", "", "time"),
        ("calendar", N_("Calendar"), "view-calendar", "", "calendar"),
        ("notes", N_("Notes"), "document-edit", "notes", "notes"),
        ("camera", N_("Camera"), "camera-web", "camera", "camera"),
        ("clipboard", N_("Clipboard"), "edit-paste", "clipboard", "clipboard"),
        ("tools", N_("Tools"), "applications-utilities", "", "tools"),
        ("agents", N_("AI agents"), "dialog-scripts", "agents", "agents"),
        ("notifications", N_("Notifications"), "notifications", "", "notifications"),
        ("sections", N_("All sections"), "view-grid", "", ""),
        ("captures", N_("Recent captures"), "camera-photo", "", ""),
        ("lyrics", N_("Lyrics"), "media-track-show-active", "", "music"),
        ("queue", N_("Up next"), "view-media-playlist", "media", "music"),
        ("downloads", N_("Downloads"), "folder-download", "downloads", "activity"),
        ("agenda", N_("Calendars"), "view-calendar", "calendars", "tools"),
        ("awake", N_("Keep awake"), "preferences-system-power-management", "awake", "time"),
        ("watch", N_("Watch a window"), "video-display", "watch", "tools"),
        ("system", N_("System"), "view-statistics-symbolic", "", ""),
        ("together", N_("Music and timer"), "chronometer", "", "music"),
    ]
    rows = [dict(key=key, label=tr(label), icon=icon, action=action, page=page,
                 terms=search_terms(action)[1] if action else words(tr(label)), external=False)
            for key, label, icon, action, page in pages]
    for row in rows:
        row['enables'] = {'captures':['clipboard','screenshot','recordings'], 'lyrics':['media'],
                          'controls':['sound','display'], 'system':['processes']}.get(
                              row['key'], [row['action']] if row['action'] else [])
    aliases = {row['action'] for row in rows if row['action']}
    rows.extend(dict(key='tool-'+key, label=action.name, icon=action.icon, action=key,
                     page='' if key in FULL_APPLICATIONS else 'tools', terms=search_terms(key)[1],
                     external=key in FULL_APPLICATIONS, enables=[key])
                for key, action in ACTIONS.items() if key not in aliases)
    groups = {
        'media': N_('Media'), 'writing': N_('Writing'),
        'capture': N_('Capture'), 'planning': N_('Planning'),
        'files': N_('Files'), 'system': N_('System'),
        'desktop': N_('Desktop'), 'input': N_('Mouse and keyboard'),
        'display': N_('Display'),
    }
    native_groups = dict.fromkeys(('music','mixer','lyrics','queue','together'),'media')
    native_groups.update(dict.fromkeys(('time','calendar','agenda','awake'),'planning'))
    native_groups.update(dict.fromkeys(('clipboard','notes'),'writing'))
    native_groups.update(dict.fromkeys(('camera','captures','watch'),'capture'))
    native_groups.update(dict.fromkeys(('files','downloads'),'files'))
    native_groups.update(dict.fromkeys(('controls','activity','agents','notifications','system'),'system'))
    category_groups = {'Sound':'media','Writing':'writing','Capture':'capture','Files':'files',
                       'System':'system','Desktop':'desktop','Input':'input','Display':'display'}
    page_keys = {'controls','mixer','files','music','activity','time','calendar','notes','camera',
                 'clipboard','tools','agents','notifications','captures','lyrics','queue',
                 'downloads','agenda','awake','system','tool-snippets','tool-emoji',
                 'tool-text-tools','tool-color-tools'}
    for row in rows:
        group = native_groups.get(row['key']) or (category_groups.get(category_for(row['action'], ACTIONS[row['action']])) if row['action'] else 'desktop')
        row.update(group=group, groupLabel=tr(groups[group]), pageChoice=row['key'] in page_keys)
    return rows


def notch_catalog():
    return {"groups": [{"key": key, "label": tr(label), "icon": icon} for key, label, icon in CATEGORIES],
            "shortcuts": notch_shortcuts(),
            "rows": [{"key": key, "label": action.name, "icon": action.icon, "group": category_for(key, action),
                      "terms": search_terms(key)[1], "immediate": key in DESKTOP_TOOLS}
                     for key, action in ACTIONS.items() if key not in FULL_APPLICATIONS]}


if __name__ == "__main__":
    print(json.dumps(notch_catalog()))
