import QtQuick
import QtQuick.Layouts

RowLayout {
    id: controls
    required property var player
    required property bool playing
    spacing: 0
    visible: !!player

    NotchCompactButton {
        objectName: "notchCompactPrevious"
        glyphSize: 14; solidGlyph: true; plain: true
        text: i18n("Previous track"); icon.name: "media-skip-backward"
        enabled: !!controls.player?.canControl && !!controls.player?.canGoPrevious
        onClicked: controls.player.Previous()
    }
    NotchCompactButton {
        objectName: "notchCompactPlay"
        glyphSize: 13; solidGlyph: true; prominent: true
        text: controls.playing ? i18n("Pause") : i18n("Play")
        icon.name: controls.playing ? "media-playback-pause" : "media-playback-start"
        enabled: !!controls.player?.canControl && (controls.playing ? !!controls.player?.canPause : !!controls.player?.canPlay)
        onClicked: controls.playing ? controls.player.Pause() : controls.player.Play()
    }
    NotchCompactButton {
        objectName: "notchCompactNext"
        glyphSize: 14; solidGlyph: true; plain: true
        text: i18n("Next track"); icon.name: "media-skip-forward"
        enabled: !!controls.player?.canControl && !!controls.player?.canGoNext
        onClicked: controls.player.Next()
    }
}
