"""Stage the installed notch layout in a disposable test home from current source."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def system_share(destination):
    source = ROOT / 'linux/share'
    for name in ('utilities', 'panel', 'widgets', 'monet_runtime'):
        shutil.copytree(source / 'monet' / name, destination / 'monet' / name,
                        ignore=shutil.ignore_patterns('*.qmlc', '*.jsc', '__pycache__'))
    package = destination / 'plasma/plasmoids/org.monet.notch'
    shutil.copytree(source / 'plasma/plasmoids/org.monet.notch', package)
    ui = package / 'contents/ui'
    shared = ('PanelInk.qml LayoutGuard.qml LayoutMath.js NoteLogic.js PanelFit.qml '
              'ClockFormat.qml TaskManagerAction.qml GlassSettings.qml SessionActivity.qml '
              'GraphicsPolicy.qml LaunchController.qml LaunchFeedback.qml FolderOpenController.qml '
              'ScrollInput.qml Month.qml DayNotes.qml NoteStore.qml NotesPopup.qml').split()
    for name in shared:
        shutil.copyfile(source / 'monet/widgets' / name, ui / name)
    for name in ('MixerModel.qml', 'VolumeMixer.qml'):
        shutil.copyfile(source / 'monet/settings-app' / name, ui / name)
    shutil.copyfile(source / 'monet/panel/ResizeGrip.qml', ui / 'ResizeGrip.qml')
    return destination
