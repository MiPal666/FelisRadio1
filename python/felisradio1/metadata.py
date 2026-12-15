"""Bounded ICY samples: audio is never proxied through the phone to Cast."""
from contextlib import contextmanager
import http.client
import re
import socket
import ssl
import time
import unicodedata
import urllib.request
from threading import Event, Lock, Thread, Timer
from urllib.parse import urljoin, urlsplit

STREAM_URL = 'https://stream.rcs.revma.com/stk8hrvb938uv'
STREAM_MIME = 'audio/aac'
MAX_REDIRECTS = 5
SAMPLE_SECONDS = 12
MAX_SAMPLE_BYTES = 524288


def metadata_url(url):
    """Only the original station and its Revma CDN may receive ICY requests."""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in url):
        raise ValueError('Invalid metadata URL')
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    if (parts.scheme != 'https' or parts.username is not None or parts.password is not None
            or parts.port not in (None, 443) or parts.fragment
            or not (host == 'rcs.revma.com' or host.endswith('.rcs.revma.com'))):
        raise ValueError('Unexpected Radio 1 metadata destination')
    return parts


def remaining_time(deadline, cancelled):
    remaining = deadline - time.monotonic()
    if cancelled() or remaining <= 0:
        raise TimeoutError('Metadata sample cancelled or timed out')
    return remaining


def abort_socket(sock):
    # HTTPResponse may retain the socket after HTTPSConnection releases it.
    # Shutting down the captured socket also interrupts trickling HTTP bodies.
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


@contextmanager
def open_metadata(request, timeout, deadline, cancelled):
    """Follow only explicitly validated HTTPS redirects; never read redirect bodies.

    Use a shared monotonic deadline for all hops and abort connected sockets
    even if data keeps arriving before their ordinary inactivity timeout.
    System DNS resolution itself is not interruptible by Python's socket timeout.
    """
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    url = request.full_url
    for hop in range(MAX_REDIRECTS + 1):
        parts = metadata_url(url)
        connection = http.client.HTTPSConnection(parts.hostname, port=443,
            timeout=min(timeout, remaining_time(deadline, cancelled)), context=context)
        response = watchdog = None
        try:
            connection.connect()
            watchdog = Timer(remaining_time(deadline, cancelled), abort_socket,
                             args=(connection.sock,))
            watchdog.daemon = True
            watchdog.start()
            target = parts.path or '/'
            if parts.query:
                target += '?' + parts.query
            connection.request('GET', target, headers=dict(request.header_items()))
            response = connection.getresponse()
            remaining_time(deadline, cancelled)
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader('Location')
                if not location or hop == MAX_REDIRECTS:
                    raise ValueError('Invalid or excessive metadata redirects')
                metadata_url(urljoin(url, location))
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError('Unexpected metadata HTTP status')
            yield response
            return
        finally:
            if watchdog is not None:
                watchdog.cancel()
            if response is not None:
                response.close()
            connection.close()



def clean_display_text(value, limit=512):
    """Keep external names single-line and remove control/bidi overrides."""
    value = ''.join(' ' if char.isspace() else char for char in str(value))
    value = ''.join(char for char in value
                    if unicodedata.category(char) not in ('Cc', 'Cf') or char in ('\u200c', '\u200d'))
    return ' '.join(value.split())[:limit].strip()


def parse_title(payload):
    payload = payload.rstrip(b'\0')
    try:
        text = payload.decode('utf-8')
    except UnicodeDecodeError:
        text = payload.decode('cp1250', errors='replace')
    match = re.search(r"(?:^|;)\s*StreamTitle='(.*?)';(?=\s*(?:[A-Za-z][A-Za-z0-9]*=|$))", text, re.S | re.I)
    return clean_display_text(match.group(1)) if match else ''


def read_exact(response, size, cancelled, deadline):
    chunks = []
    remaining = size
    while remaining:
        remaining_time(deadline, cancelled)
        chunk = response.read(min(remaining, 16384))
        remaining_time(deadline, cancelled)
        if not chunk:
            raise EOFError('Incomplete ICY block')
        chunks.append(chunk)
        remaining -= len(chunk)
    return b''.join(chunks)


def sample_title(url=STREAM_URL, cancelled=lambda: False, opener=None):
    metadata_url(url)
    request = urllib.request.Request(url, headers={
        'Icy-MetaData': '1', 'User-Agent': 'FelisRadio1/0.1', 'Accept-Encoding': 'identity'})
    deadline = time.monotonic() + SAMPLE_SECONDS
    remaining_time(deadline, cancelled)
    stream = (open_metadata(request, timeout=5, deadline=deadline, cancelled=cancelled)
              if opener is None else opener(request, timeout=5))
    with stream as response:
        remaining_time(deadline, cancelled)
        interval = int(response.headers.get('icy-metaint', 0))
        if not 0 < interval <= 262144:
            raise ValueError('Stream does not advertise a supported ICY interval')
        # Bound data usage and time even if many empty metadata blocks arrive.
        consumed = 0
        while consumed + interval + 1 <= MAX_SAMPLE_BYTES:
            read_exact(response, interval, cancelled, deadline)
            size = read_exact(response, 1, cancelled, deadline)[0] * 16
            consumed += interval + size + 1
            if consumed > MAX_SAMPLE_BYTES:
                break
            if size:
                return parse_title(read_exact(response, size, cancelled, deadline))
    return ''


class MetadataReader:
    """One sampler at a time; stop/restart never accumulates network workers."""
    def __init__(self, send):
        self.send = send
        self.lock = Lock()
        self.pending = None
        self.thread = None

    def stop(self):
        with self.lock:
            if self.pending is not None:
                self.pending[1].set()
            self.pending = None

    def start(self, request):
        with self.lock:
            if self.pending is not None:
                self.pending[1].set()
            self.pending = (request, Event())
            if self.thread is None:
                self.thread = Thread(target=self._run, name='felisradio1-metadata', daemon=True)
                self.thread.start()

    def _run(self):
        while True:
            with self.lock:
                if self.pending is None:
                    self.thread = None
                    return
                request, cancel = self.pending
            try:
                title = sample_title(cancelled=cancel.is_set)
            except Exception:
                title = ''
            if not cancel.is_set():
                try:
                    self.send('radio_metadata', dict(request=request, title=title, available=bool(title)))
                except RuntimeError:
                    pass  # The Qt receiver may have been destroyed during shutdown.
            cancel.wait(25)
