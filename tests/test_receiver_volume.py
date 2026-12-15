"""Missing Cast volume must never be treated as full volume."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from felisradio1.cast import receiver_volume

class ReceiverVolumeTests(unittest.TestCase):
    def test_only_confirmed_finite_unit_interval_values_are_accepted(self):
        self.assertIsNone(receiver_volume(None))
        self.assertIsNone(receiver_volume(SimpleNamespace()))
        for value in (None, True, '0.2', -1, 1.1, float('nan'), float('inf')):
            with self.subTest(value=value):
                self.assertIsNone(receiver_volume(SimpleNamespace(volume_level=value)))
        for value in (0, .2, 1):
            self.assertEqual(receiver_volume(SimpleNamespace(volume_level=value)), float(value))
