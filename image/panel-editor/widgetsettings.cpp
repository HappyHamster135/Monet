// SPDX-License-Identifier: GPL-3.0-or-later
#include "widgetsettings.h"
#include <Plasma/Applet>
#include <Plasma/Containment>
#include <Plasma/Corona>
#include <PlasmaQuick/AppletQuickItem>
#include <PlasmaQuick/ConfigModel>
#include <QFile>
#include <KPackage/Package>
#include <KPackage/PackageLoader>
#include <KConfigPropertyMap>
#include <QQmlComponent>
#include <QQmlContext>
#include <QTimer>

WidgetSettings::WidgetSettings(QQuickItem *parent) : QQuickItem(parent)
{
    connect(this, &QQuickItem::widthChanged, this, [this] {
        if (m_content) m_content->setWidth(width());
    });
}
WidgetSettings::~WidgetSettings() { clear(); }
QObject *WidgetSettings::applet() const { return m_applet; }
QObject *WidgetSettings::configModel() const { return m_model; }
void WidgetSettings::setApplet(QObject *value)
{
    auto *next = qobject_cast<Plasma::Applet *>(value);
    if (m_applet == next) return;
    clear();
    if (m_applet) disconnect(m_applet, nullptr, this, nullptr);
    m_applet = next;
    // Applet's configuration loader is already gone by QObject::destroyed.
    // Release its page before Applet's own destructor tears those objects down.
    if (next) connect(next, &Plasma::Applet::appletDeleted, this, [this] {
        // Derived applet data is already being destroyed: don't flush settings
        // or emit userConfiguring changes back into the dying widget.
        m_applet = nullptr; clear(); Q_EMIT appletChanged();
    });
    Q_EMIT appletChanged();
    scheduleLoad();
}
void WidgetSettings::setSource(const QUrl &value)
{
    if (m_source == value) return;
    m_source = value;
    Q_EMIT sourceChanged();
    scheduleLoad();
}
void WidgetSettings::scheduleLoad()
{
    if (m_scheduled) return;
    m_scheduled = true;
    QTimer::singleShot(0, this, [this] { m_scheduled = false; load(); });
}
void WidgetSettings::fail(const QString &message)
{
    m_error = message;
    Q_EMIT errorChanged();
}
void WidgetSettings::protectScrolling(QQuickItem *item)
{
    // A scroll through the editor belongs to its viewport. Keep third-party
    // sliders, spin boxes and selectors from consuming it as a value edit.
    if (item->metaObject()->indexOfProperty("wheelEnabled") >= 0) item->setProperty("wheelEnabled", false);
    if (!item->property("_monetScrollProtected").toBool()) {
        item->setProperty("_monetScrollProtected", true);
        connect(item, &QQuickItem::childrenChanged, this, [this, item] {
            QTimer::singleShot(0, item, [this, item] { protectScrolling(item); });
        });
    }
    for (auto *child : item->childItems()) protectScrolling(child);
}
void WidgetSettings::flush()
{
    if (m_content && m_applet) QMetaObject::invokeMethod(m_content, "flush", Qt::DirectConnection);
}
void WidgetSettings::removePage(QQuickItem *page)
{
    if (!page || !m_context || qmlEngine(page) != m_context->engine()) return;
    page->setVisible(false);
    page->deleteLater();
}
void WidgetSettings::clear()
{
    flush();
    delete m_content;
    m_content = nullptr;
    delete m_model;
    m_model = nullptr;
    delete m_context;
    m_context = nullptr;
    if (m_applet) {
        m_applet->setUserConfiguring(false);
        if (m_applet->containment() && m_applet->containment()->corona()) m_applet->containment()->corona()->requestConfigSync();
    }
    Q_EMIT configModelChanged();
    setImplicitHeight(0);
}
void WidgetSettings::load()
{
    clear();
    fail({});
    if (!m_applet || m_source.isEmpty() || !m_applet->containment()) return;
    // Reuse the live applet's engine and AppletContext. ConfigView creates a
    // separate engine/window; embedding its QML under a live Plasma scene can
    // corrupt cross-engine signal and page-stack lookups.
    auto *appletItem = PlasmaQuick::AppletQuickItem::itemForApplet(m_applet);
    if (!appletItem || !qmlContext(appletItem)) { fail(QStringLiteral("The widget is not ready.")); return; }
    m_context = new QQmlContext(qmlContext(appletItem), this);
    m_context->setContextProperty(QStringLiteral("monetWidgetSettings"), this);
    m_context->setContextProperty(QStringLiteral("configDialog"), this);
    // Match Plasma's compiled applet resource layout, honoring RootPath, with
    // KPackage resolution for filesystem widgets. This keeps model and pages
    // in one engine without creating a configuration window as an intermediary.
    QUrl modelSource;
    const auto metadata = m_applet->pluginMetaData();
    QString root = metadata.value(QStringLiteral("X-Plasma-RootPath"));
    if (root.isEmpty()) root = metadata.pluginId();
    root.replace('.', '/');
    const QString resource = QStringLiteral(":/qt/qml/plasma/applet/") + root + QStringLiteral("/config.qml");
    if (QFile::exists(resource)) modelSource = QUrl(QStringLiteral("qrc") + resource);
    else {
        const auto package = KPackage::PackageLoader::self()->loadPackage(QStringLiteral("Plasma/Applet"), metadata.pluginId());
        if (package.isValid()) modelSource = package.fileUrl("configmodel");
    }
    if (!modelSource.isEmpty()) {
        QQmlComponent modelComponent(m_context->engine(), modelSource);
        QObject *object = modelComponent.create(m_context);
        m_model = qobject_cast<PlasmaQuick::ConfigModel *>(object);
        if (m_model) { m_model->setApplet(m_applet); m_model->setParent(this); }
        else { delete object; fail(modelComponent.errorString()); return; }
    }
    m_applet->setUserConfiguring(true);
    Q_EMIT configModelChanged();
    QQmlComponent component(m_context->engine(), m_source);
    QObject *object = component.createWithInitialProperties({{QStringLiteral("parent"), QVariant::fromValue(this)}}, m_context);
    m_content = qobject_cast<QQuickItem *>(object);
    if (!m_content) {
        delete object;
        fail(component.errorString());
        return;
    }
    m_content->setParent(this);
    m_content->setParentItem(this);
    m_content->setWidth(width());
    connect(m_content, &QQuickItem::implicitHeightChanged, this, [this] { setImplicitHeight(m_content->implicitHeight()); });
    setImplicitHeight(m_content->implicitHeight());
}
QQuickItem *WidgetSettings::createPage(const QVariantMap &category, QQuickItem *parent)
{
    if (!m_context || !m_applet || !parent) return nullptr;
    fail({});
    QQmlComponent component(m_context->engine());
    const QString module = category.value(QStringLiteral("configUiModule")).toString();
    const QString name = category.value(QStringLiteral("configUiComponent")).toString();
    if (!module.isEmpty() && !name.isEmpty()) component.loadFromModule(module, name, QQmlComponent::PreferSynchronous);
    else component.loadUrl(category.value(QStringLiteral("source")).toUrl(), QQmlComponent::PreferSynchronous);
    auto *pageContext = new QQmlContext(m_context, parent);
    // Some widget pages use applicationWindow(), footer and pageStack from
    // their host. Keep those inside the embedded ApplicationItem as well.
    pageContext->setContextObject(m_content);
    QObject *object = component.beginCreate(pageContext);
    auto *item = qobject_cast<QQuickItem *>(object);
    if (!item) {
        if (object) component.completeCreate();
        delete object;
        delete pageContext;
        fail(component.errorString());
        return nullptr;
    }
    QVariantMap initial;
    auto *config = m_applet->configuration();
    for (const QString &key : config->keys()) {
        const QString property = QStringLiteral("cfg_") + key;
        if (item->metaObject()->indexOfProperty(property.toUtf8()) >= 0) initial[property] = config->value(key);
    }
    if (item->metaObject()->indexOfProperty("title") >= 0) initial[QStringLiteral("title")] = category.value(QStringLiteral("name"));
    item->setParent(parent);
    pageContext->setParent(item);
    item->setParentItem(parent);
    // The ApplicationItem may not have completed its first layout pass yet.
    // A zero-width PageRow also has zero-width columns and loops in wideMode.
    item->setWidth(qMax<qreal>(1, parent->width() > 0 ? parent->width() : width()));
    component.setInitialProperties(item, initial);
    component.completeCreate();
    if (component.isError()) { fail(component.errorString()); delete item; return nullptr; }
    protectScrolling(item);
    return item;
}
