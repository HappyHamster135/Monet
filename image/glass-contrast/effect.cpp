#include "settings.h"
#include "policy.h"
#include <effect/effect.h>
#include <effect/effecthandler.h>
#include <effect/effectwindow.h>
#include <window.h>
#include <wayland/surface.h>
#include <core/rendertarget.h>
#include <core/renderviewport.h>
#include <opengl/gltexture.h>
#include <opengl/glframebuffer.h>
#include <QDBusConnection>
#include <QElapsedTimer>
#include <QJsonArray>
#include <QJsonObject>
#include <QJsonDocument>
#include <QTimer>
#include <memory>
#include <array>
using namespace KWin;

class GlassContrast : public Effect {
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface","org.monet.GlassContrast")
public:
    GlassContrast() {
        clock.start();
        QDBusConnection::sessionBus().registerObject("/MonetGlassContrast",this,QDBusConnection::ExportAllSlots|QDBusConnection::ExportAllSignals);
        connect(&settings,&ContrastSettings::changed,this,[this] {
            samples.clear();Q_EMIT changed(state());if(isActive()) effects->addRepaintFull();
        });
        connect(effects,&EffectsHandler::windowDeleted,this,[this](EffectWindow *w) {
            if(samples.remove(w->internalId())) Q_EMIT changed(state());
        });
    }
    ~GlassContrast() override {
        Q_EMIT changed(QStringLiteral("[]"));
        QDBusConnection::sessionBus().unregisterObject("/MonetGlassContrast");
    }
    bool isActive() const override { return settings.enabled && settings.glass && !effects->isScreenLocked() && !effects->hasActiveFullScreenEffect(); }
    bool blocksDirectScanout() const override { return false; }
    int requestedEffectChainPosition() const override { return 99; }
    bool paintWindow(const RenderTarget &target,const RenderViewport &viewport,EffectWindow *w,int mask,const Region &region,WindowPaintData &data) override {
        const bool painted=effects->paintWindow(target,viewport,w,mask,region,data);
        if(!painted || !isActive() || !w->isDock() || !w->isVisible() || !w->windowClass().contains("plasmashell") || (mask & PAINT_WINDOW_TRANSFORMED))return painted;
        const QRect bounds=QRectF(w->frameGeometry()).toAlignedRect();
        // Only bars. Excludes the notch, popup panels and hidden edge triggers.
        if(std::max(bounds.width(),bounds.height())<300 || std::min(bounds.width(),bounds.height())<24 || std::min(bounds.width(),bounds.height())>220)return painted;
        if(auto surface=w->window()->surface();surface && surface->opaque().contains(RectF(6,6,bounds.width()-12,bounds.height()-12))) {
            if(samples.remove(w->internalId()))Q_EMIT changed(state());
            return painted;
        }
        auto &sample=samples[w->internalId()];
        if(sample.bounds!=bounds) { sample={};sample.bounds=bounds; }
        const auto failed=[&] {
            const bool ready=sample.decision.ready;
            sample.decision={};
            if(ready)Q_EMIT changed(state());
        };
        const auto now=clock.elapsed();
        if(now-sample.last<300) { defer(w);return painted; }
        QRect patch=bounds.adjusted(6,6,-6,-6);
        if(!QRectF(viewport.renderRect()).contains(patch))return painted;
        // A partial frame does not contain valid pixels everywhere in the
        // backing buffer. Refresh the panel region before inspecting it.
        if(!region.contains(viewport.mapToDeviceCoordinatesAligned(Rect(patch)))) { defer(w);return painted; }
        // Only a real sample consumes the throttle interval. Partial redraws
        // between deferred full paints must not keep postponing the sample.
        sample.last=now;
        QImage image;
        if(target.framebuffer()) {
            // A tiny GPU downsample of the finished glass. No screen captures,
            // stored images, timer-driven screenshot process or idle render loop.
            const bool convert=target.colorDescription()!=ColorDescription::sRGB;
            auto texture=GLTexture::allocate(convert ? GL_RGBA32F : GL_RGBA8,QSize(32,8));
            if(!texture){failed();return painted;}
            if(convert) {
                // KWin's GLES-compatible allocate() uses unsigned-byte storage
                // even when asked for RGBA32F. Use real float storage before
                // copying a color-managed target; GLES rejects a float read
                // from a normalized buffer, and 8 bits would clip HDR values.
                GLint binding=0,unpackBuffer=0;
                glGetIntegerv(GL_TEXTURE_BINDING_2D,&binding);
                glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpackBuffer);
                glBindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
                glBindTexture(GL_TEXTURE_2D,texture->texture());
                glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA32F,32,8,0,GL_RGBA,GL_FLOAT,nullptr);
                const GLenum allocationError=glGetError();
                glBindTexture(GL_TEXTURE_2D,binding);
                glBindBuffer(GL_PIXEL_UNPACK_BUFFER,unpackBuffer);
                if(allocationError!=GL_NO_ERROR){failed();return painted;}
            }
            GLFramebuffer buffer(texture.get());
            if(!buffer.valid()){failed();return painted;}
            // The scene's damage scissor is in screen pixels, not coordinates
            // of our 32x8 target. Leaving it on clips the entire sample to black.
            const bool scissored=glIsEnabled(GL_SCISSOR_TEST);
            glDisable(GL_SCISSOR_TEST);
            const bool copied=buffer.blitFromRenderTarget(target,viewport,Rect(patch),Rect(0,0,32,8));
            const GLenum copyError=glGetError();
            if(scissored)glEnable(GL_SCISSOR_TEST);
            if(!copied || copyError!=GL_NO_ERROR){failed();return painted;}
            GLFramebuffer::pushFramebuffer(&buffer);
            image=QImage(32,8,QImage::Format_RGBA8888);
            GLint alignment=4,rowLength=0,skipPixels=0,skipRows=0,packBuffer=0;
            glGetIntegerv(GL_PACK_ALIGNMENT,&alignment);
            glGetIntegerv(GL_PACK_ROW_LENGTH,&rowLength);
            glGetIntegerv(GL_PACK_SKIP_PIXELS,&skipPixels);
            glGetIntegerv(GL_PACK_SKIP_ROWS,&skipRows);
            glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING,&packBuffer);
            glBindBuffer(GL_PIXEL_PACK_BUFFER,0);
            glPixelStorei(GL_PACK_ALIGNMENT,4);
            glPixelStorei(GL_PACK_ROW_LENGTH,0);
            glPixelStorei(GL_PACK_SKIP_PIXELS,0);
            glPixelStorei(GL_PACK_SKIP_ROWS,0);
            std::array<float,32*8*4> pixels{};
            const GLenum setupError=glGetError();
            glReadPixels(0,0,32,8,GL_RGBA,convert ? GL_FLOAT : GL_UNSIGNED_BYTE,convert ? static_cast<void*>(pixels.data()) : image.bits());
            const GLenum readError=glGetError();
            glPixelStorei(GL_PACK_ALIGNMENT,alignment);
            glPixelStorei(GL_PACK_ROW_LENGTH,rowLength);
            glPixelStorei(GL_PACK_SKIP_PIXELS,skipPixels);
            glPixelStorei(GL_PACK_SKIP_ROWS,skipRows);
            glBindBuffer(GL_PIXEL_PACK_BUFFER,packBuffer);
            GLFramebuffer::popFramebuffer();
            ++readbacks;
            if(readError!=GL_NO_ERROR || setupError!=GL_NO_ERROR){failed();return painted;}
            // Preserve the source range until after color conversion; clipping
            // an HDR/linear target to 8 bits first would misclassify its glass.
            if(convert) {
                for(int y=0;y<image.height();++y)for(int x=0;x<image.width();++x) {
                    const auto c=pixels.data()+4*(y*32+x);
                    const auto rgb=target.colorDescription()->mapTo(QVector3D(c[0],c[1],c[2]),*ColorDescription::sRGB,RenderingIntent::RelativeColorimetric);
                    image.setPixelColor(x,y,QColor::fromRgbF(std::clamp(rgb.x(),0.f,1.f),std::clamp(rgb.y(),0.f,1.f),std::clamp(rgb.z(),0.f,1.f)));
                }
            }
        } else if(target.image()) {
            const QRect rect=viewport.mapToRenderTarget(Rect(patch));
            image=target.image()->copy(rect).scaled(32,8,Qt::IgnoreAspectRatio,Qt::SmoothTransformation);
        }
        if(sample.decision.observe(glassLuminance(image),now)) Q_EMIT changed(state());
        if(sample.decision.since>=0)defer(w);
        return painted;
    }
public Q_SLOTS:
    qulonglong samplingCount() const { return readbacks; }
    QString state() const {
        QJsonArray rows;
        if(isActive())for(const auto &s:samples)if(s.decision.ready) rows.append(QJsonObject{{"x",s.bounds.x()},{"y",s.bounds.y()},{"width",s.bounds.width()},{"height",s.bounds.height()},{"light",s.decision.light}});
        return QString::fromUtf8(QJsonDocument(rows).toJson(QJsonDocument::Compact));
    }
Q_SIGNALS:
    void changed(const QString &state);
private:
    void defer(EffectWindow *w) {
        const auto id=w->internalId();
        if(samples[id].pending)return;
        samples[id].pending=true;
        QTimer::singleShot(310,this,[this,id] {
            auto it=samples.find(id);if(it==samples.end())return;
            it->pending=false;
            if(isActive())effects->addRepaint(Rect(it->bounds));
        });
    }
    struct Sample { QRect bounds; ContrastDecision decision; qint64 last=-1000;bool pending=false; };
    ContrastSettings settings;
    QElapsedTimer clock;
    QHash<QUuid,Sample> samples;
    qulonglong readbacks=0;
};
KWIN_EFFECT_FACTORY(GlassContrast,"metadata.json")
#include "effect.moc"
