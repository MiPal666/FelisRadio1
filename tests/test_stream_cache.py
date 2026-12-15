"""Retain the generic no-cache regression after retiring old radio resolvers."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from felisradio1.metadata import STREAM_MIME
from felisradio1.cast import CastManager

class StreamCacheTests(unittest.TestCase):
    def test_cast_manager_does_not_cache_temporary_urls_when_disabled(self):
        resolve = Mock(side_effect=[('https://n02-eu1.rcs.revma.com/?token=ONE',STREAM_MIME),
                                  ('https://n02-eu1.rcs.revma.com/?token=TWO',STREAM_MIME)])
        manager = CastManager(Mock(),resolve,None,discovery_factory=Mock(),stream_cache_seconds=0)
        try:
            self.assertNotEqual(manager._stream('radio1',lambda:False),manager._stream('radio1',lambda:False))
            self.assertEqual(manager.cache,{})
        finally:
            manager.close()
            manager.io.shutdown(wait=True)
