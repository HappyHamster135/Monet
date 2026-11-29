// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <QObject>
#include <QVariantMap>
#include <QPalette>
#include <window.h>
#include <workspace.h>

// Use the app's requested KColorScheme without sampling any window contents.
class WindowPalette : public QObject
{
    Q_OBJECT
public:
    explicit WindowPalette(QObject *parent = nullptr) : QObject(parent) {}
    Q_INVOKABLE QVariantMap colors(QObject *target) const
    {
        auto *w = qobject_cast<KWin::Window *>(target);
        if (!w || !KWin::workspace()->windows().contains(w) || w->isDeleted()) return {};
        const auto palette = w->palette();
        return {{"background", palette.color(QPalette::Window)}, {"text", palette.color(QPalette::WindowText)}};
    }
};
