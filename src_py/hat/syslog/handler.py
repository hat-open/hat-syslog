"""Syslog handler"""

import collections
import contextlib
import errno
import logging
import os
import re
import socket
import sys
import threading
import time
import typing
import weakref

from hat import json
from hat import util
from hat.drivers import net
from hat.drivers import ssl

from hat.syslog import common
from hat.syslog import encoder


# HACK fork + getaddrinfo
import encodings.idna  # NOQA


class SyslogHandler(logging.Handler):
    """Syslog handler

    Implementation of `logging.Handler` which sends log records, encoded as
    RFC 5424 syslog messages, to remote syslog server.

    Remote syslog server is identified by `addr` which can be formatted as:

    * ``tcp://<host>:<port>`` - TCP with octet counting framing (RFC 6587)
    * ``udp://<host>:<port>`` - UDP with single message per datagram (RFC 5426)
    * ``unix:<path>`` - unix domain stream socket with octet counting framing
    * ``unixgram:<path>`` - unix domain datagram socket with single message
      per datagram
    * ``tcp+tls://<host>:<port>`` - TLS over TCP with octet counting framing
      (RFC 5425)
    * ``unix+tls:<path>`` - TLS over unix domain stream socket with octet
      counting framing

    where ``<host>`` is host name or IP address, ``<port>`` is port number and
    ``<path>`` is relative or absolute path to unix domain socket.

    Each handler instance starts its own background daemon thread which is
    responsible for connecting to remote syslog server and sending messages.
    If connection to remote syslog server could not be established or is
    broken, background thread retries connecting after `reconnect_delay`
    seconds.

    All log messages are appended to message queue (limited by `queue_size`
    number of entries) and sent to syslog server once connection to remote
    server is established. If queue is full, oldest messages are discarded.
    Once sending is possible, background thread first sends message informing
    about the number of discarded messages.

    Messages larger than `max_msg_size` bytes are replaced with message
    containing beginning of original message text (truncated so that whole
    message is not larger than `max_msg_size` bytes) and information about
    truncation. If datagram socket rejects message as too large, message is
    truncated to 2048 bytes.

    Connecting, TLS handshake and sending of each message are limited by
    `socket_timeout` seconds. If timeout expires, connection is closed and
    handled in the same way as any other connection error.

    When handler is closed, background thread stops accepting new log
    messages. If connection to remote syslog server is established, messages
    remaining in queue are sent before background thread stops. Closing waits
    at most `close_timeout` seconds for background thread to stop. If
    connection is not established or is broken during closing, remaining
    messages are discarded.

    """

    def __init__(self,
                 addr: str,
                 queue_size: int = 1024,
                 reconnect_delay: float = 5,
                 socket_timeout: float = 5,
                 close_timeout: float = 1,
                 max_msg_size: int = 64 * 1024):
        conf = _create_conf(url=addr,
                            queue_size=queue_size,
                            reconnect_delay=reconnect_delay,
                            socket_timeout=socket_timeout,
                            close_timeout=close_timeout,
                            max_msg_size=max_msg_size)

        super().__init__()

        self._syslog_conf = conf
        self._syslog_thread = _Thread(conf)

        _handlers.add(self)

    def close(self):
        """See `logging.Handler.close`"""
        self._syslog_thread.close()

        _handlers.discard(self)

        super().close()

    def emit(self, record: logging.LogRecord):
        """See `logging.Handler.emit`"""
        try:
            msg = _create_msg(self._syslog_conf, record)

        except Exception:
            self.handleError(record)
            return

        self._syslog_thread.add(msg)


_handlers: weakref.WeakSet[SyslogHandler] = weakref.WeakSet()


if hasattr(os, 'register_at_fork'):

    def _after_fork_in_child():
        for handler in list(_handlers):
            if not handler._syslog_thread.closed:
                handler._syslog_thread = _Thread(handler._syslog_conf)

    os.register_at_fork(after_in_child=_after_fork_in_child)


class _Conf(typing.NamedTuple):
    name: str
    addr: common.Address
    ssl_ctx: ssl.SSLContext | None
    queue_size: int
    reconnect_delay: float
    socket_timeout: float
    close_timeout: float
    max_msg_size: int
    hostname: str | None
    app_name: str | None


class _Connection:

    def __init__(self, conf: _Conf):
        self._conf = conf
        self._socket = None

        try:
            if isinstance(conf.addr.addr, net.TcpAddress):
                self._socket = socket.create_connection(
                    conf.addr.addr,
                    timeout=conf.socket_timeout)
                self._socket.setsockopt(socket.SOL_SOCKET,
                                        socket.SO_KEEPALIVE, 1)

            elif isinstance(conf.addr.addr, net.UdpAddress):
                addrinfos = socket.getaddrinfo(conf.addr.addr.host,
                                               conf.addr.addr.port,
                                               type=socket.SOCK_DGRAM)
                family, sock_type, proto, _, sockaddr = addrinfos[0]

                self._socket = socket.socket(family, sock_type, proto)
                self._socket.settimeout(conf.socket_timeout)
                self._socket.connect(sockaddr)

            elif isinstance(conf.addr.addr, net.UnixAddress):
                sock_type = (socket.SOCK_STREAM if conf.addr.stream
                             else socket.SOCK_DGRAM)

                self._socket = socket.socket(socket.AF_UNIX, sock_type)
                self._socket.settimeout(conf.socket_timeout)
                self._socket.connect(str(conf.addr.addr))

            else:
                raise TypeError('unsupported address type')

            if conf.ssl_ctx is not None:
                self._socket = conf.ssl_ctx.wrap_socket(self._socket)

        except Exception:
            self.close()
            raise

    def close(self):
        if self._socket:
            with contextlib.suppress(Exception):
                self._socket.close()

            self._socket = None

    def send(self, msg: common.Msg):
        if not self._socket:
            raise ConnectionError()

        msg_bytes = _encode_msg(msg, self._conf.max_msg_size)

        if self._conf.addr.stream:
            self._socket.sendall(f'{len(msg_bytes)} '.encode('utf-8') +
                                 msg_bytes)
            return

        try:
            self._socket.send(msg_bytes)
            return

        except OSError as e:
            if e.errno != errno.EMSGSIZE:
                raise

        self._socket.send(_encode_msg(msg, 2048))


class _Thread:

    def __init__(self, conf: _Conf):
        self._conf = conf
        self._queue = collections.deque(maxlen=conf.queue_size)
        self._cv = threading.Condition()
        self._closed = threading.Event()
        self._dropped = 0
        self._retry_msg = None

        self._thread = threading.Thread(target=self._run,
                                        name=conf.name,
                                        daemon=True)
        self._thread.start()

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def close(self):
        with self._cv:
            if self._closed.is_set():
                return

            self._closed.set()

            with contextlib.suppress(Exception):
                # workaround for errors/0001.txt
                self._cv.notify_all()

        with contextlib.suppress(Exception):
            self._thread.join(self._conf.close_timeout)

    def add(self, msg: common.Msg):
        with self._cv:
            if self._closed.is_set():
                return

            if len(self._queue) == self._queue.maxlen:
                self._dropped += 1

            self._queue.append(msg)

            try:
                # workaround for errors/0001.txt
                self._cv.notify_all()

            except Exception:
                pass

    def _run(self):
        while True:
            with contextlib.suppress(Exception):
                with contextlib.closing(_Connection(self._conf)) as conn:
                    self._connection_loop(conn)

            if self._closed.wait(self._conf.reconnect_delay):
                break

    def _connection_loop(self, conn: _Connection):
        msg, self._retry_msg = self._retry_msg, None
        retry = bool(msg)
        dropped = 0

        while True:
            if not msg:
                with self._cv:
                    self._dropped -= dropped

                    self._cv.wait_for(lambda: (self._closed.is_set() or
                                               self._queue or
                                               self._dropped))

                    dropped = self._dropped

                    if dropped:
                        msg = _create_dropped_msg(self._conf, dropped)

                    elif self._queue:
                        msg = self._queue.popleft()

                    else:
                        return

            try:
                conn.send(msg)

            except Exception:
                if retry:
                    with self._cv:
                        self._dropped += 1

                elif not dropped:
                    self._retry_msg = msg

                raise

            msg, retry = None, False


def _create_conf(url: str,
                 queue_size: int,
                 reconnect_delay: float,
                 socket_timeout: float,
                 close_timeout: float,
                 max_msg_size: int
                 ) -> _Conf:
    if queue_size < 1:
        raise ValueError('invalid queue_size')

    if reconnect_delay <= 0:
        raise ValueError('invalid reconnect_delay')

    if socket_timeout <= 0:
        raise ValueError('invalid socket_timeout')

    if close_timeout < 0:
        raise ValueError('invalid close_timeout')

    if max_msg_size < 2048:
        raise ValueError('invalid max_msg_size')

    addr = common.parse_address(url)

    if (isinstance(addr.addr, net.UnixAddress) and
            not hasattr(socket, 'AF_UNIX')):
        raise ValueError('unix domain sockets are not supported')

    ssl_ctx = (ssl.create_ssl_ctx(ssl.SslProtocol.TLS_CLIENT)
               if addr.tls else None)

    return _Conf(name=f'SyslogHandler({url})',
                 addr=addr,
                 ssl_ctx=ssl_ctx,
                 queue_size=queue_size,
                 reconnect_delay=reconnect_delay,
                 socket_timeout=socket_timeout,
                 close_timeout=close_timeout,
                 max_msg_size=max_msg_size,
                 hostname=_get_hostname(),
                 app_name=_get_app_name())


def _create_msg(conf: _Conf,
                record: logging.LogRecord
                ) -> common.Msg:
    hat_data = {}
    for key in ('name', 'thread', 'funcName', 'lineno'):
        value = getattr(record, key)
        if value is not None:
            hat_data[key] = str(value)

    if record.exc_info and record.exc_info[0]:
        with contextlib.suppress(Exception):
            hat_data['exc_info'] = _formatter.formatException(record.exc_info)

    if hasattr(record, 'meta'):
        with contextlib.suppress(Exception):
            hat_data['meta'] = json.encode(record.meta)

    return common.Msg(
        facility=common.Facility.USER,
        severity=_get_severity(record.levelno),
        version=1,
        timestamp=record.created,
        hostname=conf.hostname,
        app_name=conf.app_name,
        procid=str(record.process) if record.process else None,
        msgid=_header_value(hat_data.get('name', ''))[:32] or None,
        data={'hat@1': hat_data},
        msg=record.getMessage())


def _create_dropped_msg(conf: _Conf,
                        dropped: int
                        ) -> common.Msg:
    hat_data = {'name': __name__}

    return common.Msg(
        facility=common.Facility.USER,
        severity=common.Severity.ERROR,
        version=1,
        timestamp=time.time(),
        hostname=conf.hostname,
        app_name=conf.app_name,
        procid=str(os.getpid()),
        msgid=__name__[:32],
        data={'hat@1': hat_data},
        msg=f'dropped {dropped} log messages')


def _encode_msg(msg: common.Msg,
                max_msg_size: int
                ) -> util.Bytes:
    msg_bytes = encoder.msg_to_str(msg).encode('utf-8')
    if len(msg_bytes) <= max_msg_size:
        return msg_bytes

    info = f'... (truncated - original size was {len(msg_bytes)} bytes)'
    info_msg = msg._replace(msg=info)
    info_msg_size = len(encoder.msg_to_str(info_msg).encode('utf-8'))

    if info_msg_size > max_msg_size:
        info_msg = info_msg._replace(data=None)
        info_msg_size = len(encoder.msg_to_str(info_msg).encode('utf-8'))

    text = (msg.msg or '').encode('utf-8')[:max_msg_size - info_msg_size]
    text = text.decode('utf-8', errors='ignore')

    truncated_msg = info_msg._replace(msg=text + info)
    return encoder.msg_to_str(truncated_msg).encode('utf-8')


def _get_severity(levelno: int) -> common.Severity:
    if levelno >= logging.CRITICAL:
        return common.Severity.CRITICAL

    if levelno >= logging.ERROR:
        return common.Severity.ERROR

    if levelno >= logging.WARNING:
        return common.Severity.WARNING

    if levelno >= logging.INFO:
        return common.Severity.INFORMATIONAL

    return common.Severity.DEBUG


def _get_hostname() -> str | None:
    return _header_value(socket.gethostname())[:255] or None


def _get_app_name() -> str | None:
    return _header_value(sys.argv[0] if sys.argv else '')[-48:] or None


def _header_value(value: str) -> str:
    return _invalid_header_chars.sub('_', value)


_invalid_header_chars = re.compile(r'[^\x21-\x7e]')

_formatter = logging.Formatter()
