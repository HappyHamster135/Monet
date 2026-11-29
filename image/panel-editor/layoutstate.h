// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QPointer>
#include <QQuickItem>
namespace Plasma { class Applet; }

// The scripting API exposes panel applets, but not the children of embedded
// containments. Keep those operations in Plasma's GUI thread and live KConfig.
class LayoutState : public QQuickItem {
    Q_OBJECT
    Q_PROPERTY(QObject *applet READ applet WRITE setApplet NOTIFY appletChanged)
public:
    explicit LayoutState(QQuickItem *parent = nullptr);
    QObject *applet() const;
    void setApplet(QObject *value);
    Q_INVOKABLE QString capture();
    Q_INVOKABLE QString restore(const QString &payload);
Q_SIGNALS:
    void appletChanged();
private:
    QPointer<Plasma::Applet> m_applet;
};
