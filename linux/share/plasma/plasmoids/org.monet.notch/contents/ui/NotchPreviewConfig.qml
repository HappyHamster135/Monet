import QtQml

// Typed mirror of main.xml. Only explicit timer/stopwatch edits leave this object.
QtObject {
    id: config
    property var values: ({})
    property bool applying: false
    signal edited(string key, var value)
    readonly property var keys: ["tabs", "pageOrder", "hoverControls", "autoHide", "combined", "expandedWidth", "toolHeight", "leftRail", "rightRail", "reopen", "openActivity", "compactControls", "compactTitle", "compactArtwork", "wide", "gestures", "levels", "previews", "notificationBadge", "closedClock", "headerClock", "companion", "companionGreeting", "companionStyle", "companionShape", "companionColor", "companionSide", "companionVisits", "companionReactions", "companionRest", "awake", "alerts", "warnedDevices", "deadline", "countdown", "timerResult", "timerPaused", "focusRound", "timerMinutes", "focusSessions", "shortBreakMinutes", "longBreakMinutes", "longBreakEvery", "focus", "watchStart", "watchElapsed"]
    readonly property var editable: ["timerMinutes", "focusSessions", "shortBreakMinutes", "longBreakMinutes", "longBreakEvery", "watchStart", "watchElapsed"]
    onValuesChanged: {
        applying = true
        for (const key of keys) if (values[key] !== undefined) config[key] = values[key]
        applying = false
    }
    property string tabs: "music,activity,time,calendar,notes,clipboard,tools,agents,notifications"
    property string pageOrder: ""
    property bool hoverControls: true
    property bool autoHide: false
    property bool combined: true
    property int expandedWidth: 464
    property int toolHeight: 420
    property string leftRail: "time"
    property string rightRail: "controls,mixer,files"
    property string reopen: "sections"
    property bool openActivity: false
    property bool compactControls: true
    property bool compactTitle: true
    property bool compactArtwork: true
    property bool wide: false
    property bool gestures: true
    property bool levels: false
    property bool previews: false
    property bool closedClock: false
    property bool headerClock: true
    property bool notificationBadge: true
    property bool companion: false
    property string companionGreeting: ""
    property string companionStyle: "soft"
    property string companionShape: "round"
    property string companionColor: "mint"
    property string companionSide: "left"
    property string companionVisits: "normal"
    property string companionReactions: "on"
    property string companionRest: "show"
    property bool awake: true
    property bool alerts: true
    property string warnedDevices: "{}"
    property string deadline: ""
    property bool countdown: true
    property string timerResult: ""
    property double timerPaused: 0
    property int focusRound: 0
    property int timerMinutes: 25
    onTimerMinutesChanged: if (!applying) edited("timerMinutes", timerMinutes)
    property int focusSessions: 1
    onFocusSessionsChanged: if (!applying) edited("focusSessions", focusSessions)
    property int shortBreakMinutes: 5
    onShortBreakMinutesChanged: if (!applying) edited("shortBreakMinutes", shortBreakMinutes)
    property int longBreakMinutes: 15
    onLongBreakMinutesChanged: if (!applying) edited("longBreakMinutes", longBreakMinutes)
    property int longBreakEvery: 4
    onLongBreakEveryChanged: if (!applying) edited("longBreakEvery", longBreakEvery)
    property bool focus: false
    property string watchStart: ""
    onWatchStartChanged: if (!applying) edited("watchStart", watchStart)
    property double watchElapsed: 0
    onWatchElapsedChanged: if (!applying) edited("watchElapsed", watchElapsed)
}
