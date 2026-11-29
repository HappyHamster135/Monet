// SPDX-License-Identifier: GPL-3.0-or-later
#include <plugin.h>
#include "windowpalette.h"
#include <qqml.h>
#include <input.h>
#include <input_event.h>
#include <pointer_input.h>
#include <core/inputdevice.h>
#include <wayland_server.h>
#include <wayland/seat.h>
#include <effect/effecthandler.h>
#include <workspace.h>
#include <QDBusConnection>
#include <QDBusContext>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusServiceWatcher>
#include <QElapsedTimer>
#include <QJsonDocument>
#include <QJsonObject>
#include <QJsonArray>
#include <QRegularExpression>
#include <QSettings>
#include <QSet>
#include <QTimer>

using namespace KWin;
namespace {
constexpr auto modifiersMask = Qt::ControlModifier | Qt::ShiftModifier | Qt::AltModifier | Qt::MetaModifier;
struct Binding { QString target, kind, axis; int button = 0; Qt::KeyboardModifiers modifiers; };
}

class PointerShortcuts : public Plugin, public InputEventFilter, protected QDBusContext
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.monet.PointerShortcuts")
public:
    PointerShortcuts() : InputEventFilter(InputFilterOrder::GlobalShortcut)
    {
        if (!waylandServer()) return;
        auto bus = QDBusConnection::sessionBus();
        if (!bus.registerObject("/MonetPointerShortcuts", this, QDBusConnection::ExportScriptableSlots)) return;
        registered = true;
        qmlRegisterType<WindowPalette>("org.monet.windowpalette", 1, 0, "WindowPalette");
        clock.start();
        captureTimeout.setSingleShot(true);
        captureTimeout.setInterval(20000);
        connect(&captureTimeout, &QTimer::timeout, this, &PointerShortcuts::releaseCapture);
        captureOwner.setConnection(QDBusConnection::sessionBus());
        captureOwner.setWatchMode(QDBusServiceWatcher::WatchForUnregistration);
        connect(&captureOwner, &QDBusServiceWatcher::serviceUnregistered, this, &PointerShortcuts::releaseCapture);
        bus.connect({}, "/org/monet/PointerShortcuts", "org.monet.PointerShortcuts", "Changed", this, SLOT(reload()));
        connect(input(), &InputRedirection::deviceRemoved, this, [this](InputDevice *device) {
            for (auto it = swallowed.begin(); it != swallowed.end();) {
                if (it->first == device) it = swallowed.erase(it); else ++it;
            }
            updateInstalled();
        });
        reload();
    }
    ~PointerShortcuts() override { if (registered) QDBusConnection::sessionBus().unregisterObject("/MonetPointerShortcuts"); }
public Q_SLOTS:
    Q_SCRIPTABLE bool available() const { return waylandServer() != nullptr; }
    Q_SCRIPTABLE void capture(bool enabled)
    {
        if (!calledFromDBus()) return;
        if (enabled) {
            capturing = message().service(); captureOwner.setWatchedServices({capturing}); captureTimeout.start();
        } else if (capturing == message().service()) {
            capturing.clear(); captureOwner.setWatchedServices({}); captureTimeout.stop(); captureUntil = clock.elapsed() + 500;
        }
    }
private Q_SLOTS:
    void reload()
    {
        QSettings s("Monet", "PointerShortcuts"); s.sync();
        const auto object = QJsonDocument::fromJson(s.value("bindings").toString().toUtf8()).object();
        bindings.clear();
        const QRegularExpression target("^(radial|toggle|[0-9a-f]{32})$");
        QSet<QString> assigned;
        for (auto it = object.begin(); it != object.end() && bindings.size() < 64; ++it) {
            if (!target.match(it.key()).hasMatch() || !it.value().isObject()) continue;
            const auto row = it.value().toObject();
            const int mods = row.value("modifiers").toInt(-1);
            if (mods < 0 || (mods & ~int(modifiersMask))) continue;
            Binding b{it.key(), row.value("kind").toString(), {}, 0, Qt::KeyboardModifiers(mods)};
            if (b.kind == "button") {
                b.button = row.value("value").toInt();
                if (b.button < 4 || b.button > 256 || (b.button & (b.button - 1))) continue;
            } else if (b.kind == "wheel") {
                b.axis = row.value("value").toString();
                if (!mods || !QStringList{"up", "down", "left", "right"}.contains(b.axis)) continue;
            } else continue;
            const auto signature = b.kind + b.axis + QString::number(b.button) + ":" + QString::number(mods);
            if (assigned.contains(signature)) continue;
            assigned.insert(signature); bindings.push_back(b);
        }
        // A suppressed press continues to own its release even if preferences change.
        updateInstalled();
    }
private:
    void releaseCapture()
    {
        if (capturing.isEmpty()) return;
        capturing.clear(); captureOwner.setWatchedServices({}); captureTimeout.stop();
        auto call = QDBusMessage::createMethodCall("org.kde.kglobalaccel", "/kglobalaccel", "org.kde.KGlobalAccel", "blockGlobalShortcuts");
        call << false;
        QDBusConnection::sessionBus().asyncCall(call);
    }
    void updateInstalled()
    {
        const bool needed = !bindings.empty() || !swallowed.empty();
        if (needed == installed) return;
        installed = needed;
        if (installed) input()->installInputEventFilter(this);
        else input()->uninstallInputEventFilter(this);
    }
    bool allowed() const
    {
        auto *server = waylandServer();
        return capturing.isEmpty() && clock.elapsed() >= captureUntil && !workspace()->globalShortcutsDisabled() && !server->isScreenLocked()
            && !server->isKeyboardShortcutsInhibited() && !server->seat()->isDrag()
            && !input()->isSelectingWindow() && !input()->pointer()->isConstrained()
            && !(effects && effects->isMouseInterception());
    }
    void activate(const Binding &binding)
    {
        // Activate the on-demand Utilities service. No process polling or raw input reader.
        QJsonArray args;
        if (binding.target == "radial") args = {"radial", "--pointer"};
        else if (binding.target == "toggle") args = {"notch-shortcut", "toggle"};
        else args = {"wheel", binding.target};
        auto call = QDBusMessage::createMethodCall("org.monet.Utilities", "/Utilities", "org.monet.Utilities", "Present");
        call << QString::fromUtf8(QJsonDocument(args).toJson(QJsonDocument::Compact));
        QDBusConnection::sessionBus().asyncCall(call);
    }
    bool pointerButton(PointerButtonEvent *event) override
    {
        if (event->state == PointerButtonState::Released && swallowed.remove(qMakePair(event->device, event->nativeButton))) {
            updateInstalled(); return true;
        }
        if (event->state != PointerButtonState::Pressed || !allowed()) return false;
        // Never steal a chord while another button is dragging a window or selecting text.
        if (event->buttons != event->button) return false;
        for (const auto &b : bindings) {
            if (b.kind == "button" && b.button == int(event->button)
                && b.modifiers == (event->modifiersRelevantForShortcuts & modifiersMask)) {
                swallowed.insert(qMakePair(event->device, event->nativeButton)); activate(b); return true;
            }
        }
        return false;
    }
    bool pointerAxis(PointerAxisEvent *event) override
    {
        if (!allowed() || event->buttons || event->autoscroll || !event->delta
            || (event->device && event->device->isTouchpad())) return false;
        if (event->source != PointerAxisSource::Wheel && event->source != PointerAxisSource::WheelTilt
            && !(event->source == PointerAxisSource::Unknown && event->deltaV120)) return false;
        const QString direction = event->orientation == Qt::Vertical
            ? (event->delta > 0 ? "down" : "up") : (event->delta > 0 ? "right" : "left");
        for (const auto &b : bindings) {
            if (b.kind != "wheel" || b.axis != direction
                || b.modifiers != (event->modifiersRelevantForGlobalShortcuts & modifiersMask)) continue;
            const auto now = clock.elapsed();
            const bool fresh = b.target != lastTarget || now - lastWheel > 350;
            lastWheel = now; lastTarget = b.target;
            if (fresh) activate(b);
            return true; // Consume the complete burst so it cannot zoom/scroll the app underneath.
        }
        return false;
    }
    QList<Binding> bindings;
    QSet<QPair<InputDevice *, quint32>> swallowed;
    bool installed = false, registered = false;
    QString capturing, lastTarget;
    QTimer captureTimeout;
    QDBusServiceWatcher captureOwner;
    qint64 captureUntil = 0;
    QElapsedTimer clock;
    qint64 lastWheel = -1000;
};
#ifdef MONET_SHORTCUT_QML
#include <QQmlExtensionPlugin>
// Account-local previews use the same runtime-checked input implementation as
// the image module. KWin loads this extension from the preview script directory.
class PointerFactory final : public QQmlExtensionPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override { qmlRegisterType<PointerShortcuts>(uri, 1, 0, "PointerShortcuts"); }
};
#else
class PointerFactory final : public PluginFactory
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID PluginFactory_iid FILE "pointershortcuts.json")
    Q_INTERFACES(KWin::PluginFactory)
public:
    std::unique_ptr<Plugin> create() const override { return std::make_unique<PointerShortcuts>(); }
};
#endif
#include "pointershortcuts.moc"
