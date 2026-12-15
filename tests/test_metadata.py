"""ICY framing, cancellation and malformed input without network access."""
import io
import socket
from threading import Event, Timer
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import time
import urllib.request
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'python'))
from felisradio1.metadata import parse_title, sample_title, read_exact, open_metadata, STREAM_URL, abort_socket, MetadataReader

class Response(io.BytesIO):
    def __init__(self, payload, interval='4'):
        super().__init__(payload)
        self.headers = {'icy-metaint': interval}
    def read(self, size=-1):
        return super().read(min(size, 3))  # Real network reads can be short.

class MetadataTests(unittest.TestCase):
    def test_utf8_and_apostrophes(self):
        self.assertEqual(parse_title("StreamTitle='Interpret – It's alive';".encode()), "Interpret – It's alive")
    def test_external_controls_and_length(self):
        self.assertEqual(parse_title("StreamTitle='A\u202eB\nC\x01';".encode()), 'AB C')
        self.assertEqual(len(parse_title(("StreamTitle='" + 'x'*900 + "';").encode())), 512)

    def test_cast_display_name(self):
        from felisradio1.cast_discovery import display_device_name
        self.assertEqual(display_device_name('<b>\u202eKitchen\nCast</b>'), '‹b›Kitchen Cast‹/b›')

    def test_cp1250(self):
        self.assertEqual(parse_title("StreamTitle='Žlutý pes';".encode('cp1250')), 'Žlutý pes')
    def test_arbitrary_following_field(self):
        self.assertEqual(parse_title(b"StreamTitle='Artist - Track';Custom='x';\0"), 'Artist - Track')
    def test_empty_and_missing_title(self):
        self.assertEqual(parse_title(b"StreamTitle='';"), '')
        self.assertEqual(parse_title(b"StreamUrl='https://example.invalid';"), '')
    def test_short_reads_and_empty_metadata_block(self):
        metadata = b"StreamTitle='Track';"
        metadata += b'\0' * (-len(metadata) % 16)
        response = Response(b'abcd\0abcd' + bytes([len(metadata)//16]) + metadata)
        def opener(request, timeout):
            self.assertEqual(request.get_header('Icy-metadata'), '1')
            return response
        self.assertEqual(sample_title(opener=opener), 'Track')
        self.assertTrue(response.closed)
    def test_redirect_rejected_before_connection_to_untrusted_host(self):
        for destination in ('http://n02.rcs.revma.com/live', 'https://rcs.revma.com.evil.invalid/live',
                            'https://user@rcs.revma.com/live', 'https://rcs.revma.com:444/live'):
            with self.subTest(destination=destination):
                redirect = Mock(status=302)
                redirect.getheader.return_value = destination
                connection = Mock()
                connection.getresponse.return_value = redirect
                with patch('felisradio1.metadata.http.client.HTTPSConnection', return_value=connection) as factory:
                    with self.assertRaises(ValueError):
                        with open_metadata(urllib.request.Request(STREAM_URL), 5, time.monotonic()+12, lambda: False):
                            self.fail('unexpected response')
                    factory.assert_called_once()
                redirect.read.assert_not_called()
                redirect.close.assert_called_once()
                connection.close.assert_called_once()

    def test_valid_redirect_and_cleanup(self):
        redirect = Mock(status=302)
        redirect.getheader.return_value = 'https://n02.rcs.revma.com/live?token=TEST'
        response = Mock(status=200)
        first, second = Mock(), Mock()
        first.getresponse.return_value = redirect
        second.getresponse.return_value = response
        with patch('felisradio1.metadata.http.client.HTTPSConnection', side_effect=[first, second]) as factory:
            with open_metadata(urllib.request.Request(STREAM_URL), 5, time.monotonic()+12, lambda: False) as result:
                self.assertIs(result, response)
            self.assertEqual(factory.call_args_list[1].args[0], 'n02.rcs.revma.com')
            second.request.assert_called_once_with('GET', '/live?token=TEST', headers={})
        first.close.assert_called_once()
        second.close.assert_called_once()
        redirect.read.assert_not_called()
        response.close.assert_called_once()

    def test_deadline_checked_after_read(self):
        response = Mock()
        response.read.return_value = b'x'
        with patch('felisradio1.metadata.time.monotonic', side_effect=[1, 3]):
            with self.assertRaises(TimeoutError):
                read_exact(response, 1, lambda: False, 2)

    def test_watchdog_interrupts_blocked_socket(self):
        left, right = socket.socketpair()
        try:
            left.settimeout(2)
            with left.makefile('rb') as response:
                watchdog = Timer(.05, abort_socket, args=(left,))
                watchdog.start()
                try:
                    with self.assertRaises(EOFError):
                        read_exact(response, 16, lambda: False, time.monotonic()+1)
                finally:
                    watchdog.cancel()
                    watchdog.join()
        finally:
            left.close()
            right.close()

    def test_rapid_restart_uses_one_sampler_and_only_latest_request(self):
        entered, release, sent = Event(), Event(), Event()
        calls, messages = [], []
        def sample(cancelled):
            calls.append(cancelled)
            if len(calls) == 1:
                entered.set()
                if not release.wait(2):
                    raise RuntimeError('Test blocked')
            return 'Track'
        def send(event, data):
            messages.append((event, data))
            sent.set()
        reader = MetadataReader(send)
        with patch('felisradio1.metadata.sample_title', side_effect=sample):
            reader.start(1)
            worker = reader.thread
            try:
                self.assertTrue(entered.wait(1))
                reader.start(2)
                reader.start(3)
                self.assertIs(reader.thread, worker)
                self.assertTrue(calls[0]())
                release.set()
                self.assertTrue(sent.wait(1))
                self.assertEqual(len(calls), 2)
                self.assertEqual(messages, [('radio_metadata', dict(request=3, title='Track', available=True))])
            finally:
                release.set()
                reader.stop()
                worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_invalid_intervals(self):
        for interval in ('0', '-1', '262145', 'oops'):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                sample_title(opener=lambda *a, **k: Response(b'', interval))
    def test_truncated_stream(self):
        with self.assertRaises(EOFError):
            sample_title(opener=lambda *a, **k: Response(b'ab'))
    def test_cancelled_sample(self):
        with self.assertRaises(TimeoutError):
            sample_title(cancelled=lambda: True, opener=lambda *a, **k: Response(b'abcd'))
