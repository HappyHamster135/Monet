#pragma once
#include <QObject>
#include <QFileSystemWatcher>
#include <QStandardPaths>
#include <QFileInfo>
#include <QDir>
#include <KSharedConfig>
#include <KConfigGroup>
#include <KConfigWatcher>

class ContrastSettings : public QObject {
    Q_OBJECT
public:
    explicit ContrastSettings(QObject *parent=nullptr) : QObject(parent),
        config(KSharedConfig::openConfig("monet/glassrc")), watcher(KConfigWatcher::create(config)) {
        connect(watcher.data(), &KConfigWatcher::configChanged, this, [this] { refresh(); });
        directory=QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation)+"/monet";
        QDir().mkpath(directory);
        files.addPath(directory);
        connect(&files,&QFileSystemWatcher::directoryChanged,this,[this] { refresh(); });
        refresh();
    }
    bool enabled=false, glass=false;
    void setEnabled(bool value) {
        KConfigGroup group(config,"Glass");group.writeEntry("AdaptiveContrast",value,KConfig::Notify);group.sync();refresh();
    }
Q_SIGNALS:
    void changed();
private:
    void refresh() {
        config->reparseConfiguration();
        const bool next=KConfigGroup(config,"Glass").readEntry("AdaptiveContrast",false);
        const bool nextGlass=!QFileInfo::exists(directory+"/glass-off") && !QFileInfo::exists(directory+"/glass-matte");
        if(enabled!=next || glass!=nextGlass) { enabled=next;glass=nextGlass;Q_EMIT changed(); }
    }
    KSharedConfig::Ptr config;
    KConfigWatcher::Ptr watcher;
    QFileSystemWatcher files;
    QString directory;
};
