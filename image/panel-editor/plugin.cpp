// SPDX-License-Identifier: GPL-3.0-or-later
#include "widgetsettings.h"
#include "layoutstate.h"
#include <QQmlExtensionPlugin>

class MonetPanelPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override { qmlRegisterType<WidgetSettings>(uri, 1, 0, "WidgetSettings"); qmlRegisterType<LayoutState>(uri, 1, 0, "LayoutState"); }
};
#include "plugin.moc"
