// SPDX-License-Identifier: GPL-3.0-or-later
// Only run in a private home/bus with the fake helper staged by the Python fixture.
#include <QApplication>
#include <QDebug>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJSValue>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QQmlExpression>
#include <QQmlContext>
#include <QQuickWindow>
#include <QTest>
#include <KLocalizedString>
#include <Plasma/Applet>
#include <Plasma/Containment>
#include <Plasma/Corona>
#include <PlasmaQuick/AppletQuickItem>
#include <stdexcept>

class TestCorona : public Plasma::Corona {
public:
    QRect screenGeometry(uint) const override { return QRect(0, 0, 1000, 800); }
};
static void require(bool test, const char *message) { if (!test) throw std::runtime_error(message); }
static QQuickItem *find(QQuickItem *root, const QString &name) {
    if (root->objectName() == name) return root;
    for (auto child : root->childItems()) if (auto found = find(child, name)) return found;
    return nullptr;
}
static QVariantMap info(QObject *root) {
    auto value = root->property("info");
    return value.canConvert<QJSValue>() ? value.value<QJSValue>().toVariant().toMap() : value.toMap();
}
int main(int argc, char **argv) {
    QApplication app(argc, argv);
    KLocalizedString::setApplicationDomain("monet");
    try {
        TestCorona corona;
        auto panel = corona.createContainment(QStringLiteral("org.kde.panel"));
        require(panel, "Missing panel containment");
        panel->setFormFactor(Plasma::Types::Horizontal); panel->setLocation(Plasma::Types::BottomEdge);
        auto applet = panel->createApplet(QStringLiteral("org.monet.quick"));
        require(applet, "Missing staged Quick Settings applet");
        auto quick = PlasmaQuick::AppletQuickItem::itemForApplet(applet);
        require(quick, "Quick Settings root failed to instantiate");
        auto component = quick->property("fullRepresentation").value<QQmlComponent *>();
        require(component, "Missing Quick Settings full representation");
        for (int i=0; component->isLoading() && i<200; ++i) QTest::qWait(20);
        if (component->isError()) qWarning() << component->errors();
        auto representation = qobject_cast<QQuickItem *>(component->create(component->creationContext()));
        require(representation, "Quick Settings full representation failed to instantiate");
        QQuickWindow window; window.resize(440, 520);
        representation->setParentItem(window.contentItem()); representation->setSize(QSizeF(440, 520));
        window.show(); quick->setProperty("expanded", true);
        // The Python fixture supplies a real private UPower service. Wait for
        // the helper and native battery snapshot instead of overwriting info
        // while those asynchronous reads are still finishing.
        bool ready = false;
        for (int i=0; i<200; ++i) {
            const auto snapshot = info(quick);
            ready = snapshot.value("wifi").toBool() && snapshot.value("bluetooth").toBool()
                && snapshot.value("battery").toInt()==80 && quick->property("statusRequest").toString().isEmpty();
            if (ready) break;
            QTest::qWait(20);
        }
        require(ready, "Private network and native battery state did not become ready");
        auto click = [&](const QString &name) {
            auto item = find(representation, name); require(item, "Missing visible action in Quick Settings");
            QTest::mouseClick(&window, Qt::LeftButton, Qt::NoModifier,
                item->mapToScene(QPointF(item->width()/2,item->height()/2)).toPoint());
        };
        auto expression = [&](const QString &code) {
            QQmlExpression expr(qmlContext(representation),representation,code);
            auto result=expr.evaluate(); require(!expr.hasError(), "Quick sizing expression failed"); return result;
        };
        auto fit = [&](int width=440) {
            for (int i=0; i<4; ++i) {
                const int height=qCeil(expression("Layout.preferredHeight").toReal());
                window.resize(width,height); representation->setSize(QSizeF(width,height)); QTest::qWait(60);
            }
            require(expression("Layout.minimumHeight").toReal() >= expression("fittedHeight").toReal(), "Popup minimum is smaller than its contents");
        };
        fit();
        require(!find(representation,"quickControlsScroll")->property("overflowing").toBool(), "Default Quick Settings needs scrolling");
        if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-fit.png");
        const QList<QPair<QString,QString>> pages{{"wifi","wifi"},{"bluetooth","bluetooth"},{"display","night"},{"notifications","quiet"},{"battery","power"}};
        for (const auto &[tile,page] : pages) {
            const auto before = info(quick);
            click(tile == "battery" ? "quickBatteryOptions" : "quickMore-"+tile);
            // A status refresh may legitimately update other fields while a
            // pointer event is delivered. Check this control, plus the Python
            // fixture's independent check that no toggle command was sent.
            if (tile != "battery") {
                if (info(quick).value(page)!=before.value(page))
                    qWarning() << "Changed during" << tile << ":" << before << info(quick);
                require(info(quick).value(page)==before.value(page), "Chevron also toggled the tile");
            }
            require(quick->property("optionsPage").toString()==page, "Chevron opened Settings instead of inline choices");
            for(int i=0; i<200; ++i) {
                auto pane=find(representation,"quickOptionsPane");
                if(pane && !pane->property("busy").toBool()) break;
                QTest::qWait(20);
            }
            require(find(representation,"quickOptionsPane"), "Inline options never appeared");
            require(!find(representation,"quickOptionsPane")->property("busy").toBool(), "Inline choices never finished loading");
            QTest::qWait(60);
            if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-"+page+".png");
            click("quickOptionsBack");
            require(quick->property("optionsPage").toString().isEmpty(), "Back did not return to Quick Settings");
            QTest::qWait(60); fit();
        }
        QQmlExpression configure(qmlContext(quick),quick,
            "Plasmoid.configuration.tiles = 'power,network'; Plasmoid.configuration.showVolume = false;");
        configure.evaluate();
        require(!configure.hasError(), "Live configuration could not be written");
        QTest::qWait(120);
        auto powerTile=find(representation,"quickTile-power"), networkTile=find(representation,"quickTile-network");
        require(powerTile && networkTile && powerTile->isVisible() && networkTile->isVisible(), "Configured tiles missing");
        require(!find(representation,"quickTile-quiet")->isVisible(), "Disabled tile stayed visible");
        require(powerTile->mapToScene(QPointF()).x() < networkTile->mapToScene(QPointF()).x(), "Tile order was ignored");
        fit();
        const int shortHeight=window.height();
        if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-custom.png");
        QQmlExpression more(qmlContext(quick),quick,
            "Plasmoid.configuration.tiles = 'network,bluetooth,night,quiet,power,awake,microphone'; Plasmoid.configuration.showVolume = true;");
        more.evaluate(); require(!more.hasError(), "New tile configuration failed");
        auto tools=quick->property("quickTools").value<QObject *>();
        require(tools,"Missing optional tools model");
        auto micMuted=[&]() { const auto mic=tools->property("microphone").value<QJSValue>().toVariant().toMap(); return mic.value("muted").toBool(); };
        for(int i=0;i<200 && (!tools->property("awakeReady").toBool() || !find(representation,"quickTile-microphone")->property("available").toBool());++i) QTest::qWait(20);
        require(tools->property("awakeReady").toBool(), "Keep awake never loaded");
        fit(520);
        require(window.height()>shortHeight, "Popup did not grow for additional tiles");
        require(!find(representation,"quickControlsScroll")->property("overflowing").toBool(), "Full-size popup unnecessarily scrolls");
        if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-all-tiles.png");
        click("quickTile-microphone");
        for(int i=0;i<200 && !micMuted();++i) QTest::qWait(20);
        require(micMuted(), "Microphone tile did not mute the shown device");
        auto fault = [&](const QString &key) {
            QFile file(QString::fromLocal8Bit(argv[1])+"/calls.state.json");
            require(file.open(QIODevice::ReadOnly), "Missing private state");
            auto state=QJsonDocument::fromJson(file.readAll()).object(); file.close(); state[key]=true;
            require(file.open(QIODevice::WriteOnly|QIODevice::Truncate), "Private state not writable"); file.write(QJsonDocument(state).toJson());
        };
        fault("failMic"); click("quickTile-microphone");
        for(int i=0;i<200 && tools->property("microphoneError").toString().isEmpty();++i) QTest::qWait(20);
        require(!tools->property("microphoneError").toString().isEmpty() && micMuted(), "Failed mute change looked successful");
        fault("missingMic"); QMetaObject::invokeMethod(tools,"refresh");
        for(int i=0;i<200 && find(representation,"quickTile-microphone")->property("available").toBool();++i) QTest::qWait(20);
        require(!find(representation,"quickTile-microphone")->property("available").toBool(), "Removed microphone remained actionable");
        click("quickMore-awake"); QTest::qWait(100); fit(); click("quickAwake-60");
        for(int i=0;i<200 && !find(representation,"quickOptionsPane")->property("page").toString().isEmpty();++i) {
            if(tools->property("awake").value<QJSValue>().toVariant().toMap().value("duration").toInt()==3600) break;
            QTest::qWait(20);
        }
        require(tools->property("awake").value<QJSValue>().toVariant().toMap().value("duration").toInt()==3600, "Keep awake duration did not apply inline");
        click("quickOptionsBack"); fit(520); click("quickTile-awake");
        for(int i=0;i<200 && tools->property("awake").value<QJSValue>().toVariant().toMap().value("active").toBool();++i) QTest::qWait(20);
        require(!tools->property("awake").value<QJSValue>().toVariant().toMap().value("active").toBool(), "Keep awake tile did not stop its session");
        fit(240);
        require(find(representation,"quickControlsScroll")->property("overflowing").toBool(), "Small screens lost their scroll fallback");
        if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-small-screen.png");
        fit(520);
        // Exercise the actual native popup, including its frame and a stale
        // restored size; a plain QQuickWindow cannot expose those constraints.
        QQmlEngine *engine=qmlEngine(quick);
        QQmlContext popupContext(engine->rootContext());
        popupContext.setContextProperty("fixtureApplet",quick);
        popupContext.setContextProperty("fixtureAnchor",window.contentItem());
        QQmlComponent popupComponent(engine);
        popupComponent.setData("import QtQuick\nimport org.kde.plasma.core as PlasmaCore\nPlasmaCore.AppletPopup { appletInterface: fixtureApplet; visualParent: fixtureAnchor }",QUrl());
        auto nativePopup=qobject_cast<QQuickWindow *>(popupComponent.create(&popupContext));
        require(nativePopup,"Native Quick Settings popup failed to load");
        nativePopup->setProperty("mainItem",QVariant::fromValue(representation));
        nativePopup->resize(520,180); nativePopup->show(); QTest::qWait(300);
        require(!find(representation,"quickControlsScroll")->property("overflowing").toBool(), "Native popup frame clips its contents");
        const int expandedHeight=nativePopup->height();
        QQmlExpression fewer(qmlContext(quick),quick,"Plasmoid.configuration.tiles='network,bluetooth';");
        fewer.evaluate(); QTest::qWait(300);
        require(nativePopup->height()<expandedHeight,"Native popup does not shrink after removing tiles");
        require(!find(representation,"quickControlsScroll")->property("overflowing").toBool(),"Smaller native popup clips its footer");
        if(argc>1) nativePopup->grabWindow().save(QString::fromLocal8Bit(argv[1])+"/quick-native-popup.png");
        nativePopup->hide();nativePopup->setProperty("mainItem",QVariant::fromValue<QQuickItem *>(nullptr));
        representation->setParentItem(window.contentItem());delete nativePopup;fit(520);
        click("quickCustomize"); QTest::qWait(150);
        require(!quick->property("expanded").toBool(), "Edit did not dismiss Quick Settings");
        delete representation;
        // Every new icon opens its compact Monet page in the same popup.
        const QList<QPair<QString,QString>> controls{{"battery","power"},{"wifi","wifi"},{"bluetooth","bluetooth"},{"brightness",""},{"nightlight","night"},{"quiet","quiet"},{"sound",""}};
        for (const auto &[name,target] : controls) {
            auto control=panel->createApplet("org.monet."+name);
            require(control,"Missing standalone control");
            auto root=PlasmaQuick::AppletQuickItem::itemForApplet(control);
            require(root,"Standalone root failed");
            auto full=root->property("fullRepresentation").value<QQmlComponent *>();
            require(full,"Missing standalone popup");
            for(int i=0;full->isLoading() && i<100;++i) QTest::qWait(20);
            if(full->isError()) qWarning()<<full->errors();
            auto page=qobject_cast<QQuickItem *>(full->create(full->creationContext()));
            require(page,"Standalone popup failed to load");
            page->setParentItem(window.contentItem()); page->setSize(QSizeF(360,420)); window.resize(360,420);
            root->setProperty("expanded",true); QTest::qWait(250);
            if(name!="sound") require(root->property("optionsPage").toString()==target,"Standalone opened the wrong page");
            if(!target.isEmpty()) require(find(page,"quickOptionsPane"),"Standalone did not open inline controls");
            if(argc>1) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/control-"+name+".png");
            root->setProperty("expanded",false);delete page;
            auto compactComponent=root->property("compactRepresentation").value<QQmlComponent *>();
            require(compactComponent,"Missing compact control");
            auto compact=qobject_cast<QQuickItem *>(compactComponent->create(compactComponent->creationContext()));
            require(compact,"Compact control failed to load");
            compact->setParentItem(window.contentItem());
            QQmlExpression showLabels(qmlContext(root),root,
                name=="sound" ? "Plasmoid.configuration.showPercent=true" : "Plasmoid.configuration.showLabel=true");
            showLabels.evaluate();require(!showLabels.hasError(),"Could not enable status labels");
            auto status=find(compact,"compactStatusLabel");require(status,"Missing compact status label");
            for (int width : {32,64,120}) {
                compact->setSize(QSizeF(width,48));window.resize(width,48);QTest::qWait(50);
                if (width==32) require(!status->isVisible(),"Label did not yield space to its icon");
                if (status->isVisible()) {
                    const auto point=status->mapToItem(compact,QPointF());
                    require(point.x()>=0 && point.x()+status->width()<=width+1,"Status text exceeds the compact control");
                }
            }
            if (name=="battery") {
                auto badge=find(compact,"compactBattery");
                auto percent=find(compact,"compactBatteryPercent");
                require(badge && percent,"Battery percentage badge is missing");
                for (int level : {0,9,80,100}) {
                    QQmlExpression charge(qmlContext(root),root,QString("root.info = Object.assign({},root.info,{battery:%1})").arg(level));
                    charge.evaluate(); require(!charge.hasError(),"Could not set fixture battery charge");
                    for (int width : {32,64,120}) {
                        compact->setSize(QSizeF(width,48));window.resize(width,48);QTest::qWait(60);
                        require(percent->isVisible(),"Battery percentage disappeared on a narrow panel");
                        require(percent->property("text").toString()==QString::number(level)+"%","Battery percentage is not complete");
                        if(percent->property("contentWidth").toReal()>percent->width()+1) qWarning()<<"Battery overflow"<<level<<width<<percent->property("text")<<percent->width()<<percent->property("contentWidth");
                        require(percent->property("contentWidth").toReal()<=percent->width()+1,"Battery percentage does not fit inside the icon");
                        require(badge->x()>=0 && badge->x()+badge->width()<=width+1,"Battery outline exceeds the applet");
                        if(argc>1 && width==64) window.grabWindow().save(QString::fromLocal8Bit(argv[1])+"/battery-"+QString::number(level)+".png");
                    }
                }
                QQmlExpression unknown(qmlContext(root),root,"root.info = Object.assign({},root.info,{battery:null})");
                unknown.evaluate();QTest::qWait(30);
                require(percent->property("text").toString()==QString::fromUtf8("—"),"Unknown battery charge presented as a percentage");
            }
            compact->forceActiveFocus();QTest::keyClick(&window,Qt::Key_Space);QTest::qWait(40);
            require(root->property("expanded").toBool(),"Compact control could not open from the keyboard");
            root->setProperty("expanded",false);delete compact;
        }
        window.close();

        qInfo() << "Actual Quick Settings chevrons and battery button opened all five inline panels without toggling their controls.";
        return 0;
    } catch(const std::exception &error) { qCritical() << error.what(); return 1; }
}
