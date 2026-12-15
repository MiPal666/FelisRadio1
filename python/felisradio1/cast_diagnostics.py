"""Small Cast diagnostic records containing only explicitly allowed fields.

Never log exception messages, receiver names/addresses, media URLs, cookies or
request payloads. Network snapshots preserve address correlation using process-local aliases,
without publishing the addresses themselves.
"""
import hashlib
import json
import os
import re
import sys
import time

_ALLOWED = frozenset((
    'error_type', 'acknowledged', 'accepted', 'response_type', 'content_matches',
    'has_session', 'player_state', 'idle_reason', 'direct', 'cancelled', 'reason', 'origin',
    'event', 'request', 'play_request', 'revision', 'active', 'state', 'has_source',
    'volume', 'muted', 'finished', 'live', 'has_position', 'mime',
    'app_id', 'expected_app_id', 'elapsed_ms',
    'discovery_id', 'run_generation', 'zeroconf_id', 'browser_id', 'thread_alive',
    'browser_exists', 'device_count', 'scanning', 'discovery_error', 'interface_policy',
    'network', 'trigger', 'gst_debug_enabled', 'process_id',
))


_LOG_KEY = os.urandom(16)


def alias(value):
    if value is None:
        return None
    return hashlib.blake2s(str(value).encode(), key=_LOG_KEY, digest_size=8).hexdigest()


def interface_label(name):
    if name is None:
        return None
    if re.fullmatch(r'(?:lo|wlan\d+|eth\d+|rmnet(?:_data|_ipa)?\d+|wwan\d+|usb\d+|tun\d+|wg\d+)', str(name)):
        return name
    return 'if-' + alias(name)


def private_network_snapshot(state):
    """Copy only known fields; keep raw network_state internal to discovery."""
    return dict(
        interfaces=[dict(name=interface_label(row.get('name')), index=row.get('index'),
                         ipv4=alias(row.get('ipv4')), operstate=row.get('operstate'))
                    for row in state.get('interfaces', [])],
        default_route_interfaces=[interface_label(name) for name in state.get('default_route_interfaces', [])],
        bindings_available=bool(state.get('bindings_available')),
        bound_ipv4=[dict(ipv4=alias(row.get('ipv4')), interface=interface_label(row.get('interface')))
                    for row in state.get('bound_ipv4', [])])


def enabled():
    return os.environ.get('FELISRADIO1_DIAGNOSTICS', '') not in ('', '0')


def record(phase, **fields):
    if not enabled() and not fields.get('error_type'):return
    safe = {key: value for key, value in fields.items() if key in _ALLOWED}
    if 'network' in safe:
        safe['network'] = private_network_snapshot(safe['network'])
    for key in ('discovery_id', 'zeroconf_id', 'browser_id'):
        if key in safe:
            safe[key] = alias(safe[key])
    safe.pop('process_id', None)
    if safe.get('reason') not in {
            'invalid_video_id', 'missing_stream_url', 'invalid_stream_url',
            'unsupported_stream_scheme', 'unexpected_stream_host'}:
        safe.pop('reason', None)
    if not isinstance(safe.get('origin'), str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]*:[0-9]+', safe['origin']):
        safe.pop('origin', None)
    safe['timestamp_ms'] = time.time_ns() // 1_000_000
    safe['monotonic_ms'] = time.monotonic_ns() // 1_000_000
    print('Felis Radio 1 Cast ' + phase + ' ' + json.dumps(safe, sort_keys=True),
          file=sys.stderr, flush=True)


def record_failure(phase, error, **fields):
    """Report the final source location, never exception text or frame locals."""
    origin = None
    trace = error.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        origin = '{}.{}:{}'.format(frame.f_globals.get('__name__', ''),
                                  frame.f_code.co_name, trace.tb_lineno)
        trace = trace.tb_next
    record(phase, error_type=type(error).__name__,
           reason=getattr(error, 'reason', None), origin=origin, **fields)
