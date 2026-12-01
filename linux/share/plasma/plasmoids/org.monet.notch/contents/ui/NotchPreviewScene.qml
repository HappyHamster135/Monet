import QtQuick

NotchView {
    id: preview
    objectName: "interactiveNotchScene"
    embedded: true
    property var values: ({})
    property string selectedPage: "music"
    signal settingsEdited(string key, var value)
    configuration: NotchPreviewConfig {
        values: preview.values
        onEdited: (key, value) => preview.settingsEdited(key, value)
    }
    Component.onCompleted: selectPreview(selectedPage)
    onSelectedPageChanged: selectPreview(selectedPage)
}
