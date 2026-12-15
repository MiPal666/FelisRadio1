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
        syncVolume()
    }
    onReportedVolumeChanged: syncVolume()
    onVolumeKnownChanged: cancelGesture()
    onOutputTokenChanged: cancelGesture()
    onEnabledChanged: if (!enabled) cancelGesture(); else syncVolume()
    Component.onCompleted: syncVolume()
    onPressed: {
        if (!enabled || !volumeKnown) return
        gestureOutput = outputToken
        gestureStart = Math.round(reportedVolume * 100)
        gestureActive = true
    }
    onReleased: {
        var requested = Math.round(sliderValue)
        var valid = gestureActive && enabled && volumeKnown && gestureOutput === outputToken
        gestureActive = false
        if (valid && isFinite(requested) && requested !== gestureStart)
            volumeRequested(Math.max(0, Math.min(100, requested)) / 100)
        syncVolume()
    }
    onCanceled: cancelGesture()
}
