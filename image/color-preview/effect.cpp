// SPDX-License-Identifier: GPL-3.0-or-later
#include <effect/effect.h>
#include <effect/effecthandler.h>
#include <core/output.h>
#include <core/rendertarget.h>
#include <core/renderviewport.h>
#include <opengl/gltexture.h>
#include <opengl/glframebuffer.h>
#include <opengl/glshadermanager.h>
#include <opengl/glshader.h>
#include <QDBusConnection>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPainter>
#include <QPainterPath>
#include <QGuiApplication>
#include <QPalette>
#include <array>
#include <algorithm>
using namespace KWin;

class ColorPreview : public Effect {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.monet.ColorPreview")
public:
    static constexpr int GridSize = 11;
    static constexpr int CellSize = 14;
    static constexpr int GridInset = 12;
    ColorPreview() {
        QDBusConnection::sessionBus().registerObject("/MonetColorPreview", this, QDBusConnection::ExportScriptableSlots);
        connect(effects, &EffectsHandler::colorPickerActiveChanged, this, [this] {
            color = {}; zoom = {}; captured = {}; image = {}; texture.reset();
            effects->addRepaintFull();
        });
        connect(effects, &EffectsHandler::mouseChanged, this, [this] {
            if (isActive()) effects->addRepaintFull();
        });
    }
    ~ColorPreview() override {
        QDBusConnection::sessionBus().unregisterObject("/MonetColorPreview");
    }
    bool isActive() const override { return effects->isColorPickerActive() && !effects->isScreenLocked(); }
    int requestedEffectChainPosition() const override { return 0; }
    static bool supported() { return effects->isOpenGLCompositing(); }
    void prePaintScreen(ScreenPrePaintData &data) override {
        // The small pixel patch must see freshly painted content, not an old popup or an
        // undefined damaged buffer. Only the active picker requests this paint.
        if (isActive() && data.frame) data.paint |= data.screen->geometry();
        effects->prePaintScreen(data);
    }
    bool paintScreen(const RenderTarget &target, const RenderViewport &viewport, int mask,
                     const Region &region, LogicalOutput *screen) override {
        // KWin also renders a separate 1px scene to complete the pick. Never
        // decorate or sample that offscreen pass (or any thumbnail viewport).
        if (!viewport.renderRect().contains(screen->geometry()))
            return effects->paintScreen(target, viewport, mask, region, screen);
        // KWin paints the software cursor in its final overlay pass. Read the
        // composed windows before that pass, otherwise the crosshair itself
        // would be picked on virtual displays and software-cursor systems.
        captureTarget = isActive() && effects->screenAt(effects->cursorPos().toPoint()) == screen
            ? target.framebuffer() : nullptr;
        captured = {};
        if (captureTarget) {
            captured.color = Qt::black; // The scene's empty background.
            captured.pixels = QImage(GridSize, GridSize, QImage::Format_ARGB32);
            captured.pixels.fill(Qt::black);
        }
        const bool painted = effects->paintScreen(target, viewport, mask, region, screen);
        captureTarget = nullptr;
        if (!painted || !isActive()) return painted;
        const QPoint point = effects->cursorPos().toPoint();
        if (effects->screenAt(point) != screen) return painted;
        const auto sampled = captured.color;
        if (!sampled.isValid()) return painted; // Never show a stale/guessed color.
        ++samples;
        const QSize size(178, 224);
        const QRect bounds = screen->geometry();
        QPoint origin = point + QPoint(24, 24);
        if (origin.x() + size.width() > bounds.right() - 8) origin.setX(point.x() - size.width() - 24);
        if (origin.y() + size.height() > bounds.bottom() - 8) origin.setY(point.y() - size.height() - 24);
        origin.setX(std::clamp(origin.x(), bounds.left(), std::max(bounds.left(), bounds.right() - size.width() + 1)));
        origin.setY(std::clamp(origin.y(), bounds.top(), std::max(bounds.top(), bounds.bottom() - size.height() + 1)));
        geometry = QRect(origin, size);
        if (sampled != color || zoom != captured.pixels || image.devicePixelRatio() != viewport.scale()) {
            color = sampled;
            zoom = captured.pixels;
            image = QImage(size * viewport.scale(), QImage::Format_ARGB32_Premultiplied);
            image.setDevicePixelRatio(viewport.scale()); image.fill(Qt::transparent);
            QPainter painter(&image); painter.setRenderHint(QPainter::Antialiasing);
            const auto palette = QGuiApplication::palette();
            painter.setPen(QPen(palette.color(QPalette::Mid), 1));
            painter.setBrush(palette.color(QPalette::Window));
            painter.drawRoundedRect(QRectF(.5, .5, size.width()-1, size.height()-1), 14, 14);
            // Keep the enlarged pixels crisp. The two-tone center outline stays
            // visible against both very light and very dark samples.
            const QRect grid(GridInset, GridInset, GridSize * CellSize, GridSize * CellSize);
            painter.save();
            QPainterPath clip; clip.addRoundedRect(grid, 8, 8); painter.setClipPath(clip);
            painter.fillRect(grid, palette.color(QPalette::AlternateBase));
            painter.setRenderHint(QPainter::SmoothPixmapTransform, false);
            painter.drawImage(grid, zoom);
            painter.setRenderHint(QPainter::Antialiasing, false);
            painter.setPen(QPen(QColor(0, 0, 0, 40), 1));
            for (int i = 1; i < GridSize; ++i) {
                painter.drawLine(grid.left() + i * CellSize, grid.top(), grid.left() + i * CellSize, grid.bottom());
                painter.drawLine(grid.left(), grid.top() + i * CellSize, grid.right(), grid.top() + i * CellSize);
            }
            const QRectF selected(GridInset + (GridSize / 2) * CellSize,
                                  GridInset + (GridSize / 2) * CellSize, CellSize, CellSize);
            painter.setBrush(Qt::NoBrush);
            painter.setPen(QPen(Qt::black, 4)); painter.drawRect(selected);
            painter.setPen(QPen(Qt::white, 2)); painter.drawRect(selected);
            painter.restore();
            painter.setPen(QPen(palette.color(QPalette::Mid), 1));
            painter.setBrush(color); painter.drawRoundedRect(QRectF(12, 179, 32, 32), 8, 8);
            painter.setPen(palette.color(QPalette::WindowText));
            QFont font = painter.font(); font.setPixelSize(18); font.setWeight(QFont::DemiBold); painter.setFont(font);
            painter.drawText(QRect(55, 174, 115, 42), Qt::AlignVCenter | Qt::AlignLeft, color.name().toUpper());
            painter.end();
            texture = GLTexture::upload(image);
        }
        if (texture) {
            const bool blend = glIsEnabled(GL_BLEND);
            GLint sourceRgb, destRgb, sourceAlpha, destAlpha;
            glGetIntegerv(GL_BLEND_SRC_RGB, &sourceRgb); glGetIntegerv(GL_BLEND_DST_RGB, &destRgb);
            glGetIntegerv(GL_BLEND_SRC_ALPHA, &sourceAlpha); glGetIntegerv(GL_BLEND_DST_ALPHA, &destAlpha);
            glEnable(GL_BLEND); glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
            ShaderBinder shader(ShaderTrait::MapTexture | ShaderTrait::TransformColorspace);
            auto matrix = viewport.projectionMatrix();
            matrix.scale(viewport.scale());
            matrix.translate(origin.x(), origin.y());
            shader.shader()->setUniform(GLShader::Mat4Uniform::ModelViewProjectionMatrix, matrix);
            shader.shader()->setColorspaceUniforms(ColorDescription::sRGB, target.colorDescription(), RenderingIntent::RelativeColorimetric);
            texture->bind(); texture->render(size); texture->unbind();
            glBlendFuncSeparate(sourceRgb, destRgb, sourceAlpha, destAlpha);
            if (!blend) glDisable(GL_BLEND);
        }
        return painted;
    }
    bool paintWindow(const RenderTarget &target, const RenderViewport &viewport, EffectWindow *window,
                     int mask, const Region &region, WindowPaintData &data) override {
        const bool painted = effects->paintWindow(target, viewport, window, mask, region, data);
        const QPoint point = effects->cursorPos().toPoint();
        if (painted && captureTarget && captureTarget == target.framebuffer()
            && viewport.renderRect().contains(point)) {
            captured = sample(target, viewport, point);
        }
        return painted;
    }
public Q_SLOTS:
    Q_SCRIPTABLE QString state() const {
        return QString::fromUtf8(QJsonDocument(QJsonObject{{"active", isActive()},
            {"color", isActive() && color.isValid() ? color.name().toUpper() : QString()},
            {"x", geometry.x()}, {"y", geometry.y()}, {"width", geometry.width()}, {"height", geometry.height()},
            {"gridSize", GridSize}, {"cellSize", CellSize}, {"gridInset", GridInset},
            {"samples", qint64(samples)}}).toJson(QJsonDocument::Compact));
    }
private:
    struct Sample { QColor color; QImage pixels; };
    Sample sample(const RenderTarget &target, const RenderViewport &viewport, QPoint point) {
        if (!target.framebuffer()) return {};
        const QRect neighborhood(point - QPoint(GridSize / 2, GridSize / 2), QSize(GridSize, GridSize));
        const QRect clipped = neighborhood.intersected(QRectF(viewport.renderRect()).toAlignedRect());
        if (clipped.isEmpty()) return {};
        // One tiny readback contains the neighborhood and an extra exact 1px
        // sample. The latter preserves the picker's sampling footprint at
        // fractional scale instead of changing it when enlarging the patch.
        constexpr int Width = GridSize + 1, Height = GridSize;
        constexpr int Components = Width * Height * 4;
        const bool convert = target.colorDescription() != ColorDescription::sRGB;
        auto pixel = GLTexture::allocate(convert ? GL_RGBA32F : GL_RGBA8, QSize(Width, Height));
        if (!pixel) return {};
        if (convert) {
            GLint binding = 0, unpackBuffer = 0;
            glGetIntegerv(GL_TEXTURE_BINDING_2D, &binding); glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING, &unpackBuffer);
            glBindBuffer(GL_PIXEL_UNPACK_BUFFER, 0); glBindTexture(GL_TEXTURE_2D, pixel->texture());
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA32F, Width, Height, 0, GL_RGBA, GL_FLOAT, nullptr);
            const auto error = glGetError();
            glBindTexture(GL_TEXTURE_2D, binding); glBindBuffer(GL_PIXEL_UNPACK_BUFFER, unpackBuffer);
            if (error != GL_NO_ERROR) return {};
        }
        GLFramebuffer buffer(pixel.get());
        if (!buffer.valid()) return {};
        const bool scissor = glIsEnabled(GL_SCISSOR_TEST); glDisable(GL_SCISSOR_TEST);
        const bool copied = buffer.blitFromRenderTarget(target, viewport, Rect(clipped),
            Rect(clipped.translated(-neighborhood.topLeft())))
            && buffer.blitFromRenderTarget(target, viewport, Rect(point, QSize(1, 1)), Rect(GridSize, GridSize / 2, 1, 1));
        const auto copyError = glGetError();
        if (scissor) glEnable(GL_SCISSOR_TEST);
        if (!copied || copyError != GL_NO_ERROR) return {};
        GLint alignment, rowLength, skipPixels, skipRows, packBuffer;
        glGetIntegerv(GL_PACK_ALIGNMENT, &alignment); glGetIntegerv(GL_PACK_ROW_LENGTH, &rowLength);
        glGetIntegerv(GL_PACK_SKIP_PIXELS, &skipPixels); glGetIntegerv(GL_PACK_SKIP_ROWS, &skipRows);
        glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING, &packBuffer);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, 0); glPixelStorei(GL_PACK_ALIGNMENT, 4);
        glPixelStorei(GL_PACK_ROW_LENGTH, 0); glPixelStorei(GL_PACK_SKIP_PIXELS, 0); glPixelStorei(GL_PACK_SKIP_ROWS, 0);
        std::array<float, Components> fp{}; std::array<unsigned char, Components> bytes{};
        GLFramebuffer::pushFramebuffer(&buffer);
        glReadPixels(0, 0, Width, Height, GL_RGBA, convert ? GL_FLOAT : GL_UNSIGNED_BYTE, convert ? static_cast<void*>(fp.data()) : bytes.data());
        const auto readError = glGetError();
        GLFramebuffer::popFramebuffer();
        glPixelStorei(GL_PACK_ALIGNMENT, alignment); glPixelStorei(GL_PACK_ROW_LENGTH, rowLength);
        glPixelStorei(GL_PACK_SKIP_PIXELS, skipPixels); glPixelStorei(GL_PACK_SKIP_ROWS, skipRows);
        glBindBuffer(GL_PIXEL_PACK_BUFFER, packBuffer);
        if (readError != GL_NO_ERROR) return {};
        const auto at = [&](int x, int y) {
            const int offset = ((Height - 1 - y) * Width + x) * 4; // OpenGL rows are bottom-up.
            if (!convert) return QColor(bytes[offset], bytes[offset + 1], bytes[offset + 2]);
            const auto rgb = target.colorDescription()->mapTo(QVector3D(fp[offset], fp[offset + 1], fp[offset + 2]), *ColorDescription::sRGB, RenderingIntent::RelativeColorimetric);
            return QColor::fromRgbF(std::clamp(rgb.x(), 0.f, 1.f), std::clamp(rgb.y(), 0.f, 1.f), std::clamp(rgb.z(), 0.f, 1.f));
        };
        Sample result{at(GridSize, GridSize / 2), QImage(GridSize, GridSize, QImage::Format_ARGB32)};
        result.pixels.fill(Qt::transparent); // Off-screen pixels are blank, never stretched or read out of bounds.
        const auto valid = clipped.translated(-neighborhood.topLeft());
        for (int y = valid.top(); y <= valid.bottom(); ++y)
            for (int x = valid.left(); x <= valid.right(); ++x) result.pixels.setPixelColor(x, y, at(x, y));
        result.pixels.setPixelColor(GridSize / 2, GridSize / 2, result.color);
        return result;
    }
    QColor color;
    QImage zoom;
    Sample captured;
    GLFramebuffer *captureTarget = nullptr;
    QImage image;
    QRect geometry;
    std::unique_ptr<GLTexture> texture;
    qulonglong samples = 0;
};
KWIN_EFFECT_FACTORY_SUPPORTED(ColorPreview, "metadata.json", return ColorPreview::supported();)
#include "effect.moc"
