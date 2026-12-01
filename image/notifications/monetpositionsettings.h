// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QRegularExpression>
#include <QtQml/qqmlregistration.h>
#include <KConfigGroup>
#include <KConfigWatcher>
#include <KSharedConfig>

// Reuse the native notification preference file and its change notifications.
// A single entry makes a dragged position atomic; there is no polling timer.
class MonetPositionSettings : public QObject {
    Q_OBJECT
    QML_ELEMENT
    Q_PROPERTY(bool enabled READ enabled NOTIFY changed)
    Q_PROPERTY(qreal horizontal READ horizontal NOTIFY changed)
    Q_PROPERTY(qreal vertical READ vertical NOTIFY changed)
public:
    explicit MonetPositionSettings(QObject *parent = nullptr) : QObject(parent),
        m_config(KSharedConfig::openConfig(QStringLiteral("plasmanotifyrc"))),
        m_watcher(KConfigWatcher::create(m_config)) {
        connect(m_watcher.data(), &KConfigWatcher::configChanged, this, [this] { reload(); });
        reload();
    }
    bool enabled() const { return m_enabled; }
    qreal horizontal() const { return m_x / 10000.0; }
    qreal vertical() const { return m_y / 10000.0; }
Q_SIGNALS:
    void changed();
private:
    void reload() {
        const QString value = KConfigGroup(m_config, QStringLiteral("Notifications")).readEntry("MonetPosition", QString());
        const auto match = QRegularExpression(QStringLiteral("^(\\d{1,5}),(\\d{1,5})$")).match(value);
        const int x = match.captured(1).toInt(), y = match.captured(2).toInt();
        const bool valid = match.hasMatch() && x <= 10000 && y <= 10000;
        if (m_enabled == valid && m_x == x && m_y == y) return;
        m_enabled = valid; m_x = x; m_y = y;
        Q_EMIT changed();
    }
    KSharedConfig::Ptr m_config;
    KConfigWatcher::Ptr m_watcher;
    bool m_enabled = false;
    int m_x = 0, m_y = 0;
};
