// SPDX-License-Identifier: GPL-3.0-or-later
#include <QQmlComponent>
#include <QApplication>
#include <QAccessible>
#include <QQmlExpression>
#include <QQmlEngine>
#include <QQuickWindow>
#include <QQuickItem>
#include <QScopedPointer>
#include <QTest>
#include <QWheelEvent>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <KConfigPropertyMap>
#include <KConfigGroup>
#include <KConfigLoader>
#include <KLocalizedString>
#include <KPackage/PackageLoader>
#include <Plasma/Applet>
#include <Plasma/Containment>
#include <Plasma/Corona>
#include <PlasmaQuick/ConfigView>
#include <stdexcept>

class TestCorona : public Plasma::Corona {
public:
    TestCorona() { setKPackage(KPackage::PackageLoader::self()->loadPackage(QStringLiteral("Plasma/Shell"), QStringLiteral("org.kde.plasma.desktop"))); }
    QRect screenGeometry(uint) const override { return QRect(0, 0, 1280, 900); }
};
static void require(bool value, const char *message) { if (!value) throw std::runtime_error(message); }
static QQuickItem *find(QQuickItem *root, const QString &name) {
    if (root->objectName() == name) return root;
    for (auto *child : root->childItems()) if (auto *result = find(child, name)) return result;
    return nullptr;
}
static QVariant eval(QObject *object, const QString &code) {
    QQmlExpression expression(qmlContext(object), object, code);
    const auto value = expression.evaluate();
    if (expression.hasError()) throw std::runtime_error(expression.error().toString().toStdString());
    return value;
}
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    QAccessible::setActive(true);
    KLocalizedString::setApplicationDomain("monet");
    try {
        require(argc == 3, "Pass WidgetOptions.qml and screenshot directory");
        TestCorona corona;
        auto *panel = corona.createContainment(QStringLiteral("org.kde.panel"));
        require(panel, "Missing panel");
        if (qEnvironmentVariableIsSet("MONET_INLINE_SETTINGS_BASELINE")) {
            // Compare upstream runtime diagnostics on the identical private
            // profile; a widget's own warnings must not hide host regressions.
            auto *widget = panel->createApplet(QStringLiteral("org.kde.plasma.digitalclock"));
            require(widget, "Missing compiled clock");
            QScopedPointer<PlasmaQuick::ConfigView> view(new PlasmaQuick::ConfigView(widget));
            view->setSource(QUrl::fromLocalFile("/usr/share/plasma/shells/org.kde.plasma.desktop/contents/configuration/AppletConfiguration.qml"));
            require(view->rootObject(), "Upstream configuration host failed");
            view->resize(760, 640); view->show(); QTest::qWait(200);
            // Calendar plugin categories are inserted while their page loads.
            bool timeZonesVisited = false;
            for (int i = 0; i < 32 && i < eval(view->rootObject(), "configDialog.configModel.count").toInt(); ++i) {
                eval(view->rootObject(), QStringLiteral("open(configDialog.configModel.get(%1))").arg(i));
                QTest::qWait(100);
                if (eval(view->rootObject(), "!!app.currentConfigPage && 'cfg_selectedTimeZones' in app.currentConfigPage").toBool()) {
                    eval(view->rootObject(), "app.currentConfigPage.currentItem.actions[0].trigger()");
                    QTest::qWait(150);
                    timeZonesVisited = true;
                }
            }
            require(timeZonesVisited, "Baseline did not exercise time zone picker");
            view->hide();
            view.reset();
            delete widget;
            QTest::qWait(100);
            qInfo() << "Upstream configuration baseline passed";
            return 0;
        }
        auto *first = panel->createApplet(QStringLiteral("org.monet.fixture.settings"));
        auto *second = panel->createApplet(QStringLiteral("org.monet.fixture.settings"));
        require(first && second, "Missing fixture widgets");
        QQuickWindow window; window.resize(520, 720);
        QQmlEngine engine;
        const QString imports = QString::fromLocal8Bit(qgetenv("MONET_INLINE_SETTINGS_QML"));
        if (!imports.isEmpty()) engine.addImportPath(imports);
        QQmlComponent component(&engine);
        if (imports.isEmpty()) component.setData("import QtQuick\nimport org.monet.panel 1.0\nWidgetSettings {}", QUrl());
        else component.setData("import QtQuick\nimport \".\" as NativePanel\nNativePanel.WidgetSettings {}", QUrl::fromLocalFile(imports+"/org/monet/panel/Preview.qml"));
        auto *host = qobject_cast<QQuickItem *>(component.create());
        require(host, qPrintable(component.errorString()));
        QScopedPointer<QQuickItem> ownedHost(host);
        host->setParent(window.contentItem()); host->setParentItem(window.contentItem());
        host->setWidth(480); host->setX(20); host->setY(20);
        host->setProperty("source", QUrl::fromLocalFile(QString::fromLocal8Bit(argv[1])));
        host->setProperty("applet", QVariant::fromValue<QObject *>(first)); window.show(); QTest::qWait(350);
        auto *page = find(host, QStringLiteral("fixtureSettingsPage"));
        for (int i = 0; !page && i < 50; ++i) {
            QTest::qWait(100);
            page = find(host, QStringLiteral("fixtureSettingsPage"));
        }
        require(page, qPrintable(host->property("error").toString()));
        require(page->property("observedCaption").toString() == "Initial caption", "Defaults arrived after page completion");
        require(page->property("observedApplet").toUInt() == first->id(), "Settings used the panel's context");
        auto *selector = find(page, QStringLiteral("fixtureMode"));
        require(selector && !selector->property("wheelEnabled").toBool(), "Widget selector still consumes scrolling");
        const auto beforeScroll = page->mapToScene(QPointF());
        const auto point = selector->mapToScene(QPointF(15,15));
        QWheelEvent wheel(point, window.mapToGlobal(point.toPoint()), {}, QPoint(0,-120), Qt::NoButton, Qt::NoModifier, Qt::NoScrollPhase, false);
        QCoreApplication::sendEvent(&window, &wheel);
        QTest::qWait(100);
        require(page->mapToScene(QPointF()).y() < beforeScroll.y(), "Scrolling did not move the embedded settings page");
        require(selector->property("currentIndex").toInt() == 1, "Scrolling changed a widget preference");
        auto *toggle = find(page, QStringLiteral("fixtureEnabled"));
        require(toggle, "Missing checkbox");
        auto *last = find(page, QStringLiteral("fixtureLast"));
        require(last, "Missing long-page checkbox");
        last->forceActiveFocus(Qt::TabFocusReason); QTest::qWait(100);
        auto *accessible = QAccessible::queryAccessibleInterface(last);
        require(accessible && accessible->text(QAccessible::Name) == "Last option", "Widget control lacks its accessible name");
        const auto lastBounds = last->mapRectToScene(last->boundingRect());
        auto *scroll = find(host, QStringLiteral("monetEmbeddedSettingsScroll"));
        require(scroll, "Missing embedded settings viewport");
        const auto viewportBounds = scroll->mapRectToScene(scroll->boundingRect());
        require(lastBounds.top() >= viewportBounds.top()-1 && lastBounds.bottom() <= viewportBounds.bottom()+1,
                "Keyboard focus escaped the embedded settings viewport");
        QTest::keyClick(&window, Qt::Key_Space);
        require(last->property("checked").toBool(), "Keyboard could not toggle the focused widget option");
        toggle->forceActiveFocus(Qt::BacktabFocusReason); QTest::qWait(100);
        // The preceding wheel gesture can still be decelerating. Wait for the
        // focused checkbox's viewport position to settle before sending input.
        auto position = toggle->mapToScene(QPointF(15,15));
        int settled = 0;
        for (int i = 0; i < 30 && settled < 3; ++i) {
            QTest::qWait(50);
            const auto next = toggle->mapToScene(QPointF(15,15));
            settled = next == position && viewportBounds.contains(next) ? settled + 1 : 0;
            position = next;
        }
        require(settled == 3, "Focused checkbox did not settle inside its viewport");
        if (qEnvironmentVariableIsSet("MONET_INLINE_SETTINGS_DEBUG")) QTest::qWait(1500);
        QTest::mouseClick(&window, Qt::LeftButton, Qt::NoModifier, toggle->mapToScene(QPointF(15,15)).toPoint());
        require(toggle->property("checked").toBool(), "Pointer did not toggle the widget option");
        // Reload an unrelated setting while this edit awaits its save timer.
        // KConfig also notifies the old enabled value; it must not erase the
        // pending click or have its new caption overwritten by that save.
        auto *firstScheme = first->configScheme();
        firstScheme->findItemByName("caption")->setProperty(QStringLiteral("Externally refreshed caption"));
        firstScheme->blockSignals(true); firstScheme->save(); firstScheme->read(); firstScheme->blockSignals(false);
        firstScheme->configChanged();
        first->configChanged();
        for (int i = 0; i < 50 && !first->configuration()->value("enabled").toBool(); ++i) QTest::qWait(100);
        require(first->configuration()->value("enabled").toBool(), "Click was not saved to its widget");
        require(first->configuration()->value("caption").toString() == "Externally refreshed caption", "Pending click overwrote an unrelated external setting");
        require(page->property("cfg_caption").toString() == "Externally refreshed caption", "External setting did not refresh its visible control");
        page->setProperty("cfg_caption", QStringLiteral("Saved before switching"));
        host->setProperty("applet", QVariant::fromValue<QObject *>(second)); QTest::qWait(200);
        require(first->configuration()->value("caption").toString() == "Saved before switching", "Switch lost pending text");
        require(second->configuration()->value("caption").toString() == "Initial caption", "Settings leaked between widgets");
        auto *root = find(host, QStringLiteral("monetWidgetOptions"));
        require(root, "Missing options host");
        // Same KConfigLoader path as Plasma's live writeConfig scripting API.
        auto *scheme = second->configScheme();
        scheme->findItemByName("enabled")->setProperty(true);
        scheme->blockSignals(true); scheme->save(); scheme->read(); scheme->blockSignals(false);
        scheme->configChanged();
        second->configChanged();
        QTest::qWait(250);
        page = find(host, QStringLiteral("fixtureSettingsPage"));
        require(page->property("cfg_enabled").toBool(), qPrintable(QString("External restore did not refresh visible controls: stored=%1, live=%2").arg(second->config().group("General").readEntry("enabled", false)).arg(second->configuration()->value("enabled").toBool())));
        for (const QString &plugin : {QStringLiteral("org.kde.plasma.digitalclock"), QStringLiteral("org.kde.plasma.systemtray")}) {
            auto *widget = panel->createApplet(plugin); require(widget, "Missing compiled widget");
            host->setProperty("applet", QVariant::fromValue<QObject *>(widget)); QTest::qWait(350);
            root = find(host, QStringLiteral("monetWidgetOptions"));
            require(root && host->property("error").toString().isEmpty(), qPrintable(host->property("error").toString()));
            const int count = eval(root, "categories.length").toInt();
            require(count > 0, "Compiled widget categories were missing");
            bool timeZonesVisited = false;
            for (int i = 0; i < 32 && i < eval(root, "categories.length").toInt(); ++i) {
                eval(root, QStringLiteral("open(%1)").arg(i)); QTest::qWait(100);
                require(host->property("error").toString().isEmpty(), qPrintable(host->property("error").toString()));
                require(eval(root, "!!page").toBool(), "Compiled settings page failed");
                require(eval(root, "applicationWindow().pageStack.currentItem === pageWrapper").toBool(), "Settings page was not attached to the visible stack");
                if (plugin.endsWith("digitalclock") && eval(root, "'currentIndex' in page").toBool()) {
                    // The clock embeds its own page stack and replaces the
                    // host footer while browsing zones. Both routes stay here.
                    eval(root, "page.currentItem.actions[0].trigger()"); QTest::qWait(150);
                    require(eval(root, "page.currentIndex === 1").toBool(), "Cannot browse time zones inline");
                    eval(root, "page.currentIndex = 0"); QTest::qWait(80);
                    require(eval(root, "page.currentIndex === 0").toBool(), "Cannot return from time zone picker");
                    timeZonesVisited = true;
                }
                window.grabWindow().save(QString::fromLocal8Bit(argv[2])+"/"+plugin+QString::number(i)+".png");
            }
            if (plugin.endsWith("digitalclock")) require(timeZonesVisited, "Calendar plugins hid the Time Zones category");
            qInfo() << "Removing widget with settings open:" << plugin;
            delete widget; QTest::qWait(30);
        }
        int visibleWindows = 0;
        for (auto *candidate : QGuiApplication::topLevelWindows()) if (candidate->isVisible()) ++visibleWindows;
        require(visibleWindows == 1, "Widget settings opened a second window");
        // Save/undo nested preferences through the same module used by Plasma.
        // The tray's children are not exposed by the desktop scripting API.
        QQmlComponent stateComponent(&engine);
        stateComponent.setData("import QtQuick\nimport org.monet.panel 1.0\nLayoutState {}", QUrl());
        QScopedPointer<QObject> state(stateComponent.create());
        require(!state.isNull(), qPrintable(stateComponent.errorString()));
        state->setProperty("applet", QVariant::fromValue<QObject *>(panel));
        auto call = [&](const char *method, const QJsonObject &payload = {}) {
            QString result;
            if (QString::fromLatin1(method) == "capture")
                require(QMetaObject::invokeMethod(state.data(), method, Q_RETURN_ARG(QString, result)), "Capture invocation failed");
            else require(QMetaObject::invokeMethod(state.data(), method, Q_RETURN_ARG(QString, result),
                Q_ARG(QString, QString::fromUtf8(QJsonDocument(payload).toJson(QJsonDocument::Compact)))), "Restore invocation failed");
            const auto parsed = QJsonDocument::fromJson(result.toUtf8()).object();
            require(parsed["ok"].toBool(), qPrintable(result));
            return parsed;
        };
        auto *tray = qobject_cast<Plasma::Containment *>(panel->createApplet(QStringLiteral("org.kde.plasma.systemtray")));
        require(tray, "Tray is not a nested containment");
        auto *nested = tray->createApplet(QStringLiteral("org.monet.fixture.settings"));
        require(nested, "Could not create nested preferences fixture");
        host->setProperty("applet", QVariant::fromValue<QObject *>(nested)); QTest::qWait(200);
        const QStringList escaped = {QStringLiteral("commas, are preserved"), QStringLiteral("slashes\\and\nnewlines"), QStringLiteral("Unicode 🎨")};
        nested->config().group("Extra").writeEntry("list", escaped);
        nested->config().group("Extra").writeEntry("colour", QColor(20, 40, 60, 128));
        const auto childId = nested->id();
        const auto original = call("capture")["widgets"].toObject();
        QJsonObject childRow;
        for (const auto &entry : original[QString::number(tray->id())].toArray())
            if (entry.toObject()["plugin"] == "org.monet.fixture.settings") childRow = entry.toObject();
        const auto ini = QByteArray::fromBase64(childRow["settings"].toString().toLatin1());
        require(ini.contains("caption=Initial caption"), qPrintable(QString("Nested defaults missing: ")+QString::fromUtf8(ini)));
        nested->config().group("General").writeEntry("caption", "Changed caption");
        nested->config().group("Extra").writeEntry("list", QStringList{"lost"});
        nested->config().group("Extra").writeEntry("added", true);
        call("restore", original); QTest::qWait(250);
        require(nested->id() == childId, "Restore replaced an existing child");
        require(nested->configuration()->value("caption").toString() == "Initial caption", "Restore did not update the live child configuration");
        page = find(host, QStringLiteral("fixtureSettingsPage"));
        require(page && page->property("cfg_caption").toString() == "Initial caption", "Restore did not update visible nested settings");
        require(nested->config().group("Extra").readEntry("list", QStringList()) == escaped, "Restore damaged escaped string lists");
        require(nested->config().group("Extra").readEntry("colour", QColor()) == QColor(20, 40, 60, 128), "Restore damaged colour type");
        require(!nested->config().group("Extra").hasKey("added"), "Restore left a new nested preference");
        require(call("capture")["widgets"].toObject() == original, "Nested round trip changed snapshot");
        QPointer<Plasma::Applet> newService = tray->createApplet(QStringLiteral("org.monet.fixture.settings"));
        call("restore", original);
        require(newService && !newService->destroyed(), "Restore removed a newly available tray item");
        delete newService.data();
        const auto oldTrayId = tray->id();
        delete tray; QTest::qWait(50);
        tray = qobject_cast<Plasma::Containment *>(panel->createApplet(QStringLiteral("org.kde.plasma.systemtray")));
        require(tray && tray->id() != oldTrayId, "Tray recreation failed");
        QJsonObject recreated{{QString::number(tray->id()), original[QString::number(oldTrayId)]}};
        call("restore", recreated); QTest::qWait(250);
        require(call("capture")["widgets"].toObject() == recreated, "Recreating tray lost nested settings");
        delete tray;
        qInfo() << "Nested layouts: defaults, live refresh, escaped values, identity and tray recreation passed";
        qInfo() << "Inline settings: initial values, correct context, pointer edits, switch flush, external restore, compiled clock/tray categories and one visible window passed";
    } catch (const std::exception &error) { qCritical() << error.what(); return 1; }
    return 0;
}
