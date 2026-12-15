import logging
import re
import socket

import pytest

from hat import util
from hat.drivers import net

from hat.syslog import common
from hat.syslog import encoder
import hat.syslog.handler


unix_only = pytest.mark.skipif(not hasattr(socket, 'AF_UNIX'),
                               reason='unix domain sockets not available')


class Receiver:

    def __init__(self, addr):
        self._addr = common.parse_address(addr)
        self._conn = None
        self._buffer = b''

        if isinstance(self._addr.addr, net.UnixAddress):
            family = socket.AF_UNIX
            bind_addr = str(self._addr.addr)

        else:
            family = socket.AF_INET
            bind_addr = (self._addr.addr.host, self._addr.addr.port)

        sock_type = (socket.SOCK_STREAM if self._addr.stream
                     else socket.SOCK_DGRAM)

        self._socket = socket.socket(family, sock_type)
        self._socket.settimeout(5)
        self._socket.bind(bind_addr)

        if self._addr.stream:
            self._socket.listen()

    def close(self):
        if self._conn:
            self._conn.close()

        self._socket.close()

    def receive(self):
        if not self._addr.stream:
            return self._socket.recv(0x10000)

        if not self._conn:
            self._conn, _ = self._socket.accept()
            self._conn.settimeout(5)

        while b' ' not in self._buffer:
            self._read()

        size, self._buffer = self._buffer.split(b' ', 1)
        size = int(size)

        while len(self._buffer) < size:
            self._read()

        msg_bytes, self._buffer = self._buffer[:size], self._buffer[size:]
        return msg_bytes

    def receive_msg(self):
        msg_bytes = self.receive()
        return encoder.msg_from_str(msg_bytes.decode('utf-8'))

    def _read(self):
        data = self._conn.recv(0x10000)
        if not data:
            raise ConnectionError()

        self._buffer += data


@pytest.fixture(params=['tcp',
                        'udp',
                        pytest.param('unix', marks=unix_only),
                        pytest.param('unixgram', marks=unix_only)])
def addr(request, tmp_path):
    if request.param == 'tcp':
        return f'tcp://127.0.0.1:{util.get_unused_tcp_port()}'

    if request.param == 'udp':
        return f'udp://127.0.0.1:{util.get_unused_udp_port()}'

    return f'{request.param}:{tmp_path / "syslog.sock"}'


@pytest.fixture
def create_receiver(addr):
    receivers = []

    def create_receiver():
        receiver = Receiver(addr)
        receivers.append(receiver)
        return receiver

    yield create_receiver

    for receiver in receivers:
        receiver.close()


@pytest.fixture
def create_handler(addr):
    handlers = []

    def create_handler(**kwargs):
        handler = hat.syslog.handler.SyslogHandler(addr=addr,
                                                   reconnect_delay=0.01,
                                                   **kwargs)
        handlers.append(handler)
        return handler

    yield create_handler

    for handler in handlers:
        handler.close()


def log(handler, msg, level=logging.INFO):
    record = logging.makeLogRecord({'msg': msg,
                                    'levelno': level,
                                    'levelname': logging.getLevelName(level)})
    handler.handle(record)


@pytest.mark.parametrize("kwargs", [
    {'addr': 'tls://127.0.0.1:6514'},
    {'addr': 'udp://127.0.0.1:514', 'queue_size': 0},
    {'addr': 'udp://127.0.0.1:514', 'reconnect_delay': 0},
    {'addr': 'udp://127.0.0.1:514', 'socket_timeout': 0},
    {'addr': 'udp://127.0.0.1:514', 'close_timeout': -1},
    {'addr': 'udp://127.0.0.1:514', 'max_msg_size': 2047},
])
def test_invalid_args(kwargs):
    with pytest.raises(ValueError):
        hat.syslog.handler.SyslogHandler(**kwargs)


@pytest.mark.parametrize("level, severity", [
    (logging.DEBUG, common.Severity.DEBUG),
    (logging.INFO, common.Severity.INFORMATIONAL),
    (25, common.Severity.INFORMATIONAL),
    (logging.WARNING, common.Severity.WARNING),
    (logging.ERROR, common.Severity.ERROR),
    (logging.CRITICAL, common.Severity.CRITICAL),
])
def test_severity(create_receiver, create_handler, level, severity):
    receiver = create_receiver()
    handler = create_handler()

    log(handler, 'abc', level)

    msg = receiver.receive_msg()
    assert msg.severity == severity


def test_reconnect(addr, create_receiver, create_handler):
    if addr.startswith('udp:'):
        pytest.skip('udp messages sent without receiver are lost')

    handler = create_handler()

    log(handler, 'abc')

    receiver = create_receiver()
    msg = receiver.receive_msg()
    assert msg.msg == 'abc'


def test_queue_full(addr, create_receiver, create_handler):
    if addr.startswith('udp:'):
        pytest.skip('udp messages sent without receiver are lost')

    handler = create_handler(queue_size=2)

    for i in range(5):
        log(handler, f'msg {i}')

    receiver = create_receiver()
    assert receiver.receive_msg().msg == 'dropped 3 log messages'
    assert receiver.receive_msg().msg == 'msg 3'
    assert receiver.receive_msg().msg == 'msg 4'


def test_close_sends_queued_msgs(create_receiver, create_handler):
    receiver = create_receiver()
    handler = create_handler()

    for i in range(10):
        log(handler, f'msg {i}')

    handler.close()

    msgs = [receiver.receive_msg().msg for _ in range(10)]
    assert msgs == [f'msg {i}' for i in range(10)]


def test_msg_too_large(create_receiver, create_handler):
    receiver = create_receiver()
    handler = create_handler(max_msg_size=2048)

    log(handler, 'x' * 5000)

    msg_bytes = receiver.receive()
    assert len(msg_bytes) <= 2048

    msg = encoder.msg_from_str(msg_bytes.decode('utf-8'))
    assert re.fullmatch(r'x+\.\.\. '
                        r'\(truncated - original size was \d+ bytes\)',
                        msg.msg)
