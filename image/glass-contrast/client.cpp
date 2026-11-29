#include "settings.h"
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCallWatcher>
#include <QDBusPendingReply>
#include <QDBusServiceWatcher>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQuickWindow>
#include <QCoreApplication>
#include <QQmlExtensionPlugin>

class ContrastStore : public QObject {
    Q_OBJECT
public:
    ContrastSettings settings;
    QJsonArray samples;
    explicit ContrastStore(QObject *parent) : QObject(parent),settings(this) {
        auto bus=QDBusConnection::sessionBus();
        bus.connect("org.kde.KWin","/MonetGlassContrast","org.monet.GlassContrast","changed",this,SLOT(receive(QString)));
        auto watcher=new QDBusServiceWatcher("org.kde.KWin",bus,QDBusServiceWatcher::WatchForOwnerChange,this);
        connect(watcher,&QDBusServiceWatcher::serviceOwnerChanged,this,[this] { samples={};Q_EMIT changed();request(); });
        connect(&settings,&ContrastSettings::changed,this,[this] { Q_EMIT changed();request(); });
        request();
    }
    static ContrastStore *instance() { static auto store=new ContrastStore(QCoreApplication::instance());return store; }
    void request() {
        auto message=QDBusMessage::createMethodCall("org.kde.KWin","/MonetGlassContrast","org.monet.GlassContrast","state");
        auto pending=new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message,1000),this);
        connect(pending,&QDBusPendingCallWatcher::finished,this,[this,pending] {
            QDBusPendingReply<QString> result=*pending;if(!result.isError())receive(result.value());pending->deleteLater();
        });
    }
public Q_SLOTS:
    void receive(const QString &json) { samples=QJsonDocument::fromJson(json.toUtf8()).array();Q_EMIT changed(); }
Q_SIGNALS:
    void changed();
};
class PanelContrast : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool enabled READ enabled WRITE setEnabled NOTIFY changed)
    Q_PROPERTY(bool glass READ glass NOTIFY changed)
    Q_PROPERTY(bool ready READ ready NOTIFY changed)
    Q_PROPERTY(bool light READ light NOTIFY changed)
    Q_PROPERTY(QQuickWindow* surface READ surface WRITE setSurface NOTIFY changed)
public:
    explicit PanelContrast(QObject *parent=nullptr) : QObject(parent),store(ContrastStore::instance()) {
        connect(store,&ContrastStore::changed,this,&PanelContrast::changed);
    }
    bool enabled()const{return store->settings.enabled;}
    void setEnabled(bool value){store->settings.setEnabled(value);}
    bool glass()const{return store->settings.glass;}
    bool ready()const{return !sample().isEmpty();}
    bool light()const{return sample().value("light").toBool();}
    QQuickWindow *surface()const{return window;}
    void setSurface(QQuickWindow *value) {
        if(window==value)return;
        if(window)disconnect(window,nullptr,this,nullptr);
        window=value;
        if(window) {
            connect(window,&QWindow::xChanged,this,&PanelContrast::changed);
            connect(window,&QWindow::yChanged,this,&PanelContrast::changed);
            connect(window,&QWindow::widthChanged,this,&PanelContrast::changed);
            connect(window,&QWindow::heightChanged,this,&PanelContrast::changed);
            connect(window,&QWindow::visibleChanged,this,&PanelContrast::changed);
        }
        Q_EMIT changed();
    }
Q_SIGNALS:
    void changed();
private:
    QJsonObject sample()const {
        if(!window || !enabled() || !glass() || !window->isVisible())return {};
        const auto center=window->geometry().center();
        for(const auto &row:store->samples) {
            auto s=row.toObject();
            const QRect bounds(s["x"].toInt(),s["y"].toInt(),s["width"].toInt(),s["height"].toInt());
            // A popup is a different window even if it overlaps its panel.
            if(bounds.contains(center) && std::abs(bounds.width()-window->width())<8 && std::abs(bounds.height()-window->height())<8)return s;
        }
        return {};
    }
    ContrastStore *store;
    QPointer<QQuickWindow> window;
};
class ContrastClientPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri)override{qmlRegisterType<PanelContrast>(uri,1,0,"PanelContrast");}
};
#include "client.moc"
