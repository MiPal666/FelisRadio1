"""Run the actual shared volume control with a Slider stand-in that breaks value bindings."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which('qmlscene-qt5'), 'Host Qt5 qmlscene required')
class SyncedVolumeTests(unittest.TestCase):
    def test_device_switch_external_update_and_gesture_are_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            module = root / 'Sailfish' / 'Silica'
            module.mkdir(parents=True)
            (module / 'qmldir').write_text('module Sailfish.Silica\nSlider 1.0 Slider.qml\nsingleton Theme 1.0 Theme.qml\n')
            (module / 'Theme.qml').write_text('pragma Singleton\nimport QtQuick 2.6\nQtObject { property real horizontalPageMargin: 20 }\n')
            (module / 'Slider.qml').write_text('''import QtQuick 2.6
Item {
 property real value: 0
 readonly property real sliderValue: value
 property real minimumValue: 0
 property real maximumValue: 1
 property real stepSize: 1
 property bool animateValue: true
 property string valueText
 property string label
 signal pressed()
 signal released()
 signal canceled()
}''')
            shutil.copy(ROOT / 'qml/SyncedVolumeSlider.qml', root)
            (root / 'Harness.qml').write_text('''import QtQuick 2.6
Item {
 id: harness
 property real reported: 1
 property bool known: true
 property bool available: true
 property string output: "phone:0"
 property var sent: []
 SyncedVolumeSlider {
   id: slider
   width: 440
   height: 80
   reportedVolume: harness.reported
   volumeKnown: harness.known
   outputToken: harness.output
   enabled: harness.known && harness.available
   onVolumeRequested: harness.sent.push(level)
 }
 function check(ok, message) {
   if (!ok) throw new Error(message)
 }
 Timer {
   interval: 50; running: true
   onTriggered: {
     try {
       check(slider.value === 100, "initial phone gain")
       output = "cast:1"; reported = .2
       check(slider.value === 20 && sent.length === 0, "100 to 20 without command")
       slider.beginGesture(400); slider.finishGesture(400)
       check(sent.length === 0 && slider.value === 20, "tap far from handle sends nothing")
       slider.beginGesture(100); slider.finishGesture(103)
       check(sent.length === 0 && slider.value === 20, "touch jitter sends nothing")
       slider.beginGesture(100); slider.moveGesture(120); slider.finishGesture(120)
       check(sent.length === 1 && sent[0] === .25, "one intentional command")
       reported = .25
       check(slider.value === 25, "ack restores reported gain")
       reported = .35
       check(slider.value === 35 && sent.length === 1, "external change after manual write")
       slider.beginGesture(50); slider.moveGesture(400)
       available = false; output = "group:2"; reported = .15; available = true
       slider.finishGesture(400)
       check(slider.value === 15 && sent.length === 1, "old gesture cannot change group")
       known = false
       check(!slider.enabled && slider.valueText === "—", "unknown is not 100")
       slider.beginGesture(0); slider.moveGesture(400); slider.finishGesture(400)
       check(sent.length === 1, "unknown output cannot receive command")
       reported = 0; known = true
       check(slider.enabled && slider.value === 0, "actual zero remains valid")
       slider.beginGesture(0); slider.moveGesture(240); slider.cancelGesture(); slider.finishGesture(240)
       check(slider.value === 0 && sent.length === 1, "cancel sends nothing")
       output = "phone:3"; reported = 1
       check(slider.value === 100 && sent.length === 1, "phone gain restored")
       console.warn("VOLUME_SYNC_DONE")
     } catch (error) {
       console.warn("VOLUME_SYNC_FAILED", error)
     }
     Qt.quit()
   }
 }
}''')
            env = dict(os.environ, QT_FORCE_STDERR_LOGGING='1', QT_QPA_PLATFORM='offscreen',
                       QT_QUICK_BACKEND='software', QML2_IMPORT_PATH=str(root))
            result = subprocess.run(['qmlscene-qt5', str(root / 'Harness.qml')], env=env,
                                    capture_output=True, text=True, timeout=8)
        log = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, log)
        self.assertNotIn('VOLUME_SYNC_FAILED', log)
        self.assertNotIn('ReferenceError', log)
        self.assertNotIn('Binding loop', log)
        self.assertIn('VOLUME_SYNC_DONE', log)
