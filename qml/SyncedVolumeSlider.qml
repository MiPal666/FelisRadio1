import QtQuick 2.6
import Sailfish.Silica 1.0

// Receiver reports are authoritative. Only a completed user gesture writes volume.
Slider {
    id: control
    property real reportedVolume: 0
    property bool volumeKnown: true
    property string outputToken: ""
    property bool gestureActive: false
    property string gestureOutput: ""
    property int gestureStart: 0
    property real gestureX: 0
    property bool dragged: false
    readonly property real dragThreshold: 8
    readonly property real dragSpan: Math.max(1, width - 2 * Theme.horizontalPageMargin)
    signal volumeRequested(real level)

    minimumValue: 0
    maximumValue: 100
    stepSize: 1
    animateValue: false
    valueText: volumeKnown ? Math.round(sliderValue) + " %" : "—"

    function syncVolume() {
        if (!gestureActive)
            value = volumeKnown ? Math.round(Math.max(0, Math.min(1, reportedVolume)) * 100) : 0
    }
    function cancelGesture() {
        gestureActive = false
        dragged = false
        syncVolume()
    }
    onReportedVolumeChanged: syncVolume()
    onVolumeKnownChanged: cancelGesture()
    onOutputTokenChanged: cancelGesture()
    onEnabledChanged: if (!enabled) cancelGesture(); else syncVolume()
    Component.onCompleted: syncVolume()
    // Capture pointer events before the native Slider can jump to a tap.
    // Relative movement preserves the starting gain even when the press is off the handle.
    function beginGesture(x) {
        if (!enabled || !volumeKnown) return
        gestureOutput = outputToken
        gestureStart = Math.round(reportedVolume * 100)
        gestureX = x
        dragged = false
        gestureActive = true
    }
    function moveGesture(x) {
        if (!gestureActive || !enabled || !volumeKnown || gestureOutput !== outputToken) return
        var delta = x - gestureX
        if (!dragged && Math.abs(delta) < dragThreshold) return
        dragged = true
        value = Math.max(0, Math.min(100, Math.round(gestureStart + delta * 100 / dragSpan)))
    }
    function finishGesture(x) {
        moveGesture(x)
        var requested = Math.round(value)
        var valid = gestureActive && dragged && enabled && volumeKnown && gestureOutput === outputToken
        gestureActive = false
        dragged = false
        if (valid && isFinite(requested) && requested !== gestureStart)
            volumeRequested(Math.max(0, Math.min(100, requested)) / 100)
        syncVolume()
    }
    MouseArea {
        anchors.fill: parent
        z: 1000
        enabled: control.enabled && control.volumeKnown
        preventStealing: true
        onPressed: control.beginGesture(mouse.x)
        onPositionChanged: if (pressed) control.moveGesture(mouse.x)
        onReleased: control.finishGesture(mouse.x)
        onCanceled: control.cancelGesture()
    }
}
