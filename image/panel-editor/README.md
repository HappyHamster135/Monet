# Inline widget settings

The `org.monet.panel` module hosts a widget's own configuration pages inside the
Monet taskbar editor. Plasma supplies the correct applet context, translation
domain and category model for compiled and filesystem widgets. The existing
applet engine is reused for the model and all page content. Compiled widgets use
Plasma's resource layout (including RootPath); filesystem widgets use KPackage.
Each page receives its configuration before component completion;
only declared `cfg_` properties are populated. Pending changes are saved before
switching items. Undo refreshes the visible page from the live configuration.

`LayoutState` connects the live Corona to `/Monet/PanelLayout` on Plasma's session
bus. Desktop layout history uses it for children of embedded containments, which
the scripting API does not expose. Snapshots include schema defaults and preserve
KConfig's typed wire format. Restoring refreshes the existing configuration maps;
missing children are recreated while newly available tray services are retained.
Structural groups, layout identity and transient Monet activity are excluded.
The bridge only traverses panel applets, never desktop widget or application data.

This uses PlasmaQuick's version-dependent AppletQuickItem and ConfigModel interfaces. The build and
installer verify the exact Qt/Plasma/KConfig libraries and transitive runtime
packages. Rebuild when those dependencies change. The bundle includes matching
source and license. It never replaces upstream libraries.
