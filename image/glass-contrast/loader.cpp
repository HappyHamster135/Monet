#include <effect/effecthandler.h>
#include <QCoreApplication>
#include <QQmlExtensionPlugin>
#include <qqml.h>
#include <QQmlParserStatus>
#include <QUrl>
class ContrastLoader : public QObject, public QQmlParserStatus {
    Q_OBJECT
    Q_INTERFACES(QQmlParserStatus)
    Q_PROPERTY(QUrl pluginRoot MEMBER root)
public:
    void classBegin()override{}
    void componentComplete()override {
        const auto path=root.toLocalFile();
        if(path.isEmpty() || !KWin::effects)return;
        QCoreApplication::addLibraryPath(path);
        KWin::effects->loadEffect("monetcontrast");
        QCoreApplication::removeLibraryPath(path);
    }
private:
    QUrl root;
};
class ContrastLoaderPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri)override{qmlRegisterType<ContrastLoader>(uri,1,0,"ContrastLoader");}
};
#include "loader.moc"
