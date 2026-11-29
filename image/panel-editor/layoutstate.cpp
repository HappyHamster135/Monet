// SPDX-License-Identifier: GPL-3.0-or-later
#include "layoutstate.h"
#include <KConfig>
#include <KConfigGroup>
#include <KConfigLoader>
#include <Plasma/Applet>
#include <Plasma/Containment>
#include <Plasma/Corona>
#include <QCoreApplication>
#include <QDBusConnection>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QSet>
#include <QTemporaryFile>
#include <algorithm>
#include <stdexcept>

namespace {
using Plasma::Applet;
using Plasma::Containment;
using Plasma::Corona;
constexpr int Limit = 4 * 1024 * 1024;
const QSet<QString> Structural = {"plugin", "immutability", "formfactor", "location", "activityId", "wallpaperplugin", "lastScreen", "SystrayContainmentId"};
const QSet<QString> OmittedGroups = {"Applets", "Configuration", "MonetLayout", "ConfigDialog"};
QString json(const QJsonObject &object) { return QString::fromUtf8(QJsonDocument(object).toJson(QJsonDocument::Compact)); }
void require(bool condition, const char *message) { if (!condition) throw std::runtime_error(message); }
bool runtimeKey(Applet *applet, const QString &key) {
    const auto plugin = applet->pluginMetaData().pluginId();
    if (plugin == "org.monet.notch") return QSet<QString>{"deadline", "warnedDevices", "timerResult", "timerPaused", "focusRound", "focus", "watchStart", "watchElapsed"}.contains(key);
    if (plugin == "org.monet.transfers") return key == "openRequest" || key == "hiddenTransfers";
    return plugin == "org.monet.menu" && key == "favoritesPinned";
}
QString identity(Applet *applet) {
    return applet->config().group("MonetLayout").readEntry("identity", "t"+QString::number(applet->id()));
}
QStringList groupPath(KConfigGroup group) {
    QStringList path;
    while (group.isValid() && !group.name().isEmpty() && group.name() != "<default>") {
        path.prepend(group.name()); group = group.parent();
    }
    return path;
}
KConfigGroup at(KConfigGroup group, const QStringList &path) {
    for (const auto &name : path) group = group.group(name);
    return group;
}
// Sanitize a disposable copy, never the live group: copying a complete
// subtree into a live container before pruning would delete its child widgets.
void sanitizePreferences(Applet *applet, KConfigGroup group, int depth = 0) {
    require(depth <= 8, "Widget settings are nested too deeply.");
    for (const auto &key : group.keyList())
        if ((depth == 0 && Structural.contains(key)) || runtimeKey(applet, key)) group.deleteEntry(key);
    for (const auto &name : group.groupList()) {
        if (OmittedGroups.contains(name)) group.group(name).deleteGroup();
        else sanitizePreferences(applet, group.group(name), depth+1);
    }
}
QByteArray preferences(Applet *applet) {
    QTemporaryFile file;
    require(file.open(), "Could not capture widget preferences.");
    KConfig config(file.fileName(), KConfig::SimpleConfig);
    KConfigGroup root(&config, QStringLiteral("Preferences"));
    applet->config().copyTo(&root);
    sanitizePreferences(applet, root);
    // Include defaults without writing them to the live widget. A snapshot
    // remains identical when a preference goes from implicit to explicit.
    if (auto *scheme = applet->configScheme()) {
        const auto prefix = groupPath(applet->config());
        for (auto *item : scheme->items()) {
            auto path = item->group().split(QChar(0x1d), Qt::SkipEmptyParts);
            if (path.mid(0, prefix.size()) == prefix) path = path.mid(prefix.size());
            require(path.size() <= 8, "Invalid widget preference group.");
            if (std::any_of(path.begin(), path.end(), [](const auto &name) { return OmittedGroups.contains(name); }) || runtimeKey(applet, item->key())) continue;
            at(root, path).writeEntry(item->key(), item->property());
        }
    }
    require(config.sync(), "Could not serialize widget preferences.");
    // KConfig sync atomically replaces the file; the temporary handle still
    // refers to the old inode. Reopen the path after syncing.
    QFile stored(file.fileName());
    require(stored.open(QIODevice::ReadOnly), "Could not read widget preferences.");
    return stored.readAll();
}
void erasePreferences(Applet *applet, KConfigGroup group, int depth = 0) {
    require(depth <= 8, "Widget settings are nested too deeply.");
    for (const auto &key : group.keyList())
        if (!(depth == 0 && Structural.contains(key)) && !runtimeKey(applet, key)) group.deleteEntry(key);
    for (const auto &name : group.groupList())
        if (!OmittedGroups.contains(name)) erasePreferences(applet, group.group(name), depth+1);
}
void applyPreferences(Applet *applet, const QByteArray &data) {
    QTemporaryFile file;
    require(file.open() && file.write(data) == data.size() && file.flush(), "Could not restore widget preferences.");
    KConfig saved(file.fileName(), KConfig::SimpleConfig);
    KConfigGroup source(&saved, QStringLiteral("Preferences"));
    sanitizePreferences(applet, source);
    KConfigGroup destination = applet->config();
    erasePreferences(applet, destination);
    // KConfig preserves escaped lists, colours, fonts and paths. Protected
    // groups are absent from source, so existing structure remains untouched.
    source.copyTo(&destination);
    if (auto *scheme = applet->configScheme()) {
        const bool blocked = scheme->blockSignals(true);
        scheme->read(); scheme->blockSignals(blocked);
        Q_EMIT scheme->configChanged();
    }
    applet->configChanged();
}
Containment *embedded(Applet *applet, Corona *corona) {
    if (auto *container = qobject_cast<Containment *>(applet)) return container;
    // Support Plasma versions with a separate tray containment too.
    if (applet->pluginMetaData().pluginId() == "org.kde.plasma.systemtray") {
        const auto id = applet->config().readEntry("SystrayContainmentId", 0u);
        for (auto *container : corona->containments()) if (container->id() == id) return container;
    }
    return nullptr;
}
QList<Applet *> panelItems(Corona *corona) {
    QList<Applet *> result;
    for (auto *panel : corona->containments())
        if (panel->containmentType() == Containment::Panel || panel->containmentType() == Containment::CustomPanel)
            result.append(panel->applets());
    return result;
}
QJsonArray captureChildren(Containment *container, Corona *corona, int depth, int &count) {
    require(depth <= 4, "Too many nested widget containers.");
    auto children = container->applets();
    std::sort(children.begin(), children.end(), [](auto *a, auto *b) { return identity(a) < identity(b); });
    QJsonArray rows;
    for (auto *child : children) {
        if (child->destroyed()) continue;
        require(++count <= 512, "Too many nested widgets.");
        QJsonObject row{{"key", identity(child)}, {"plugin", child->pluginMetaData().pluginId()},
                        {"settings", QString::fromLatin1(preferences(child).toBase64())}};
        if (auto *nested = embedded(child, corona)) row["nested"] = captureChildren(nested, corona, depth+1, count);
        rows.append(row);
    }
    return rows;
}
void validateRows(const QJsonArray &rows, int depth, int &count, QSet<QString> &keys) {
    require(depth <= 4 && rows.size() <= 128, "Too many nested widgets.");
    static const QRegularExpression token("^[a-zA-Z0-9_-]{1,80}$"), plugin("^[a-zA-Z0-9_.-]{1,180}$");
    for (const auto &value : rows) {
        require(value.isObject() && ++count <= 512, "Invalid nested widget.");
        const auto row = value.toObject();
        const auto key = row["key"].toString();
        require(token.match(key).hasMatch() && !keys.contains(key) && plugin.match(row["plugin"].toString()).hasMatch(), "Invalid nested widget identity.");
        keys.insert(key);
        const auto encoded = row["settings"].toString().toLatin1();
        require(row["settings"].isString() && encoded.size() <= Limit &&
                QByteArray::fromBase64(encoded).toBase64() == encoded, "Invalid nested widget preferences.");
        if (row.contains("nested")) {
            require(row["nested"].isArray(), "Invalid nested widget container.");
            validateRows(row["nested"].toArray(), depth+1, count, keys);
        }
    }
}
void restoreChildren(Containment *container, Corona *corona, const QJsonArray &rows) {
    QList<Applet *> available;
    for (auto *child : container->applets()) if (!child->destroyed()) available.append(child);
    QList<QPair<QPointer<Applet>, QJsonObject>> chosen;
    // Match existing identities first; freshly recreated trays get new IDs.
    // Fall back to the plugin, preserving preferences and IDs on existing trays.
    for (const auto &value : rows) {
        const auto row = value.toObject();
        auto found = std::find_if(available.begin(), available.end(), [&](auto *child) { return identity(child) == row["key"].toString(); });
        if (found == available.end()) found = std::find_if(available.begin(), available.end(), [&](auto *child) { return child->pluginMetaData().pluginId() == row["plugin"].toString(); });
        Applet *child = found == available.end() ? container->createApplet(row["plugin"].toString()) : *found;
        require(child && child->pluginMetaData().pluginId() == row["plugin"].toString(), "Could not restore a nested widget.");
        if (found != available.end()) available.erase(found);
        chosen.append({child, row});
    }
    for (const auto &[child, row] : chosen) {
        require(!child.isNull(), "A nested widget disappeared during restore.");
        applyPreferences(child, QByteArray::fromBase64(row["settings"].toString().toLatin1()));
        child->config().group("MonetLayout").writeEntry("identity", row["key"].toString());
        if (row.contains("nested")) {
            auto *nested = embedded(child, corona);
            require(nested, "A nested container could not be restored.");
            restoreChildren(nested, corona, row["nested"].toArray());
        }
    }
    // A newly available device/service can add tray children after the layout
    // was saved. Their lifetime belongs to the tray model, not layout history.
    // The parent's restored enabled/hidden preferences control visibility.
}
}

class LayoutBridge : public QObject {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.monet.PanelLayout1")
public:
    QPointer<Corona> corona;
    explicit LayoutBridge(QObject *parent) : QObject(parent) {
        QDBusConnection::sessionBus().registerObject("/Monet/PanelLayout", this, QDBusConnection::ExportAllSlots);
    }
public Q_SLOTS:
    QString capture() {
        try {
            require(!corona.isNull(), "Open the desktop editor before saving this layout.");
            QJsonObject widgets;
            int count = 0;
            for (auto *applet : panelItems(corona)) if (!applet->destroyed())
                if (auto *container = embedded(applet, corona)) widgets[QString::number(applet->id())] = captureChildren(container, corona, 0, count);
            const auto result = json({{"ok", true}, {"widgets", widgets}});
            require(result.size() <= Limit, "This layout is too large.");
            return result;
        } catch (const std::exception &error) { return json({{"ok", false}, {"problem", QString::fromUtf8(error.what())}}); }
    }
    QString restore(const QString &payload) {
        try {
            require(corona && payload.size() <= Limit, "Invalid nested layout request.");
            const auto document = QJsonDocument::fromJson(payload.toUtf8());
            require(document.isObject(), "Invalid nested layout request.");
            const auto widgets = document.object();
            const auto applets = panelItems(corona);
            int count = 0;
            QSet<QString> keys;
            QList<QPair<QPointer<Containment>, QJsonArray>> containers;
            for (auto it = widgets.begin(); it != widgets.end(); ++it) {
                bool valid = false; const auto id = it.key().toUInt(&valid);
                require(valid && it.value().isArray(), "Invalid nested layout target.");
                auto found = std::find_if(applets.begin(), applets.end(), [id](auto *applet) { return applet->id() == id && !applet->destroyed(); });
                require(found != applets.end(), "A layout item disappeared during restore.");
                auto *container = embedded(*found, corona);
                require(container, "The layout item is not a widget container.");
                validateRows(it.value().toArray(), 0, count, keys);
                containers.append({container, it.value().toArray()});
            }
            for (const auto &[container, rows] : containers) {
                require(!container.isNull(), "A container disappeared during restore.");
                restoreChildren(container, corona, rows);
            }
            corona->requestConfigSync();
            return json({{"ok", true}});
        } catch (const std::exception &error) { return json({{"ok", false}, {"problem", QString::fromUtf8(error.what())}}); }
    }
};
static LayoutBridge *bridge() {
    static QPointer<LayoutBridge> instance;
    if (!instance) instance = new LayoutBridge(QCoreApplication::instance());
    return instance;
}
LayoutState::LayoutState(QQuickItem *parent) : QQuickItem(parent) { bridge(); }
QObject *LayoutState::applet() const { return m_applet; }
void LayoutState::setApplet(QObject *value) {
    auto *applet = qobject_cast<Plasma::Applet *>(value);
    if (m_applet == applet) return;
    m_applet = applet;
    auto *container = qobject_cast<Plasma::Containment *>(applet);
    if (!container && applet) container = applet->containment();
    if (container) bridge()->corona = container->corona();
    Q_EMIT appletChanged();
}
QString LayoutState::capture() { return bridge()->capture(); }
QString LayoutState::restore(const QString &payload) { return bridge()->restore(payload); }
#include "layoutstate.moc"
