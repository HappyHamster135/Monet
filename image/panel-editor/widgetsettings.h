// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QPointer>
#include <QQuickItem>
#include <QUrl>
namespace Plasma { class Applet; }
namespace PlasmaQuick { class ConfigModel; }
class QQmlContext;

// Reuses Plasma's applet context and category model, but never shows its
// configuration window. The actual pages live inside the Monet editor.
class WidgetSettings : public QQuickItem {
    Q_OBJECT
    Q_PROPERTY(QObject *applet READ applet WRITE setApplet NOTIFY appletChanged)
    Q_PROPERTY(QUrl source READ source WRITE setSource NOTIFY sourceChanged)
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)
    Q_PROPERTY(QObject *configModel READ configModel NOTIFY configModelChanged)
public:
    explicit WidgetSettings(QQuickItem *parent = nullptr);
    ~WidgetSettings() override;
    QObject *applet() const;
    QObject *configModel() const;
    void setApplet(QObject *value);
    QUrl source() const { return m_source; }
    void setSource(const QUrl &value);
    QString error() const { return m_error; }
    Q_INVOKABLE QQuickItem *createPage(const QVariantMap &category, QQuickItem *parent);
    Q_INVOKABLE void removePage(QQuickItem *page);
    Q_INVOKABLE void flush();
Q_SIGNALS:
    void appletChanged();
    void sourceChanged();
    void errorChanged();
    void saved();
    void configModelChanged();
private:
    void scheduleLoad();
    void load();
    void clear();
    void fail(const QString &message);
    void protectScrolling(QQuickItem *item);
    QPointer<Plasma::Applet> m_applet;
    QPointer<QQmlContext> m_context;
    QPointer<PlasmaQuick::ConfigModel> m_model;
    QPointer<QQuickItem> m_content;
    QUrl m_source;
    QString m_error;
    bool m_scheduled = false;
};
