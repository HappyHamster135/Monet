#include <effect/effecthandler.h>
#include <QCoreApplication>
#include <QQmlExtensionPlugin>
#include <qqml.h>
#include <QQmlParserStatus>
#include <QUrl>
class ColorPreviewLoader : public QObject, public QQmlParserStatus {
    Q_OBJECT
    Q_INTERFACES(QQmlParserStatus)
    Q_PROPERTY(QUrl pluginRoot MEMBER root)
public:
    void classBegin()override{}
    void componentComplete()override {
        const auto path=root.toLocalFile();
        if(path.isEmpty() || !KWin::effects)return;
        QCoreApplication::addLibraryPath(path);
        KWin::effects->loadEffect("monetcolorpreview");
        QCoreApplication::removeLibraryPath(path);
    }
private:
    QUrl root;
};
class ColorPreviewLoaderPlugin : public QQmlExtensionPlugin {
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri)override{qmlRegisterType<ColorPreviewLoader>(uri,1,0,"ColorPreviewLoader");}
};
#include "loader.moc"
