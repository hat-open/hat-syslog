"""Syslog server implementation"""

from pathlib import Path
import functools
import logging
import typing

from hat import aio
from hat import util
from hat.drivers import net
from hat.drivers import ssl

from hat.syslog.server import common
from hat.syslog.server import encoder


mlog: logging.Logger = logging.getLogger(__name__)
"""Module logger"""

MsgCb: typing.TypeAlias = aio.AsyncCallable[[common.Msg], None]
"""Message callback"""


async def create_syslog_server(addr: common.Address,
                               msg_cb: MsgCb,
                               *,
                               cert_path: Path | None = None,
                               key_path: Path | None = None,
                               receive_queue_size: int = 1024,
                               max_msg_size: int = 64 * 1024
                               ) -> aio.Resource:
    """Create syslog server"""
    if addr.tls:
        if cert_path is None:
            raise ValueError('tls syslog server requires certificate path')

        ssl_ctx = ssl.create_ssl_ctx(ssl.SslProtocol.TLS_SERVER,
                                     cert_path=cert_path,
                                     key_path=key_path)

    else:
        ssl_ctx = None

    if addr.stream:
        on_connection = functools.partial(_connection_loop, msg_cb,
                                          max_msg_size)
        server = await net.listen(connection_cb=on_connection,
                                  addr=addr.addr,
                                  bind_connections=True,
                                  ssl=ssl_ctx)

    else:
        if isinstance(addr.addr, net.UdpAddress):
            datagram_type = net.DatagramType.UDP

        elif isinstance(addr.addr, net.UnixAddress):
            datagram_type = net.DatagramType.UNIX

        else:
            raise TypeError('unsupported address type')

        server = await net.create_endpoint(
            datagram_type=datagram_type,
            local_addr=addr.addr,
            receive_queue_size=receive_queue_size)

        server.async_group.spawn(_endpoint_loop, msg_cb, server)

    mlog.debug('listening for syslog messages on %s', addr.addr)

    return server


async def _connection_loop(msg_cb: MsgCb,
                           max_msg_size: int,
                           conn: net.Connection):
    try:
        buff = bytearray()

        while True:
            msg_bytes = _read_msg_bytes(buff, max_msg_size)
            if msg_bytes is None:
                buff.extend(await conn.read())
                continue

            msg = _decode_msg(msg_bytes)
            if msg:
                await _notify_msg(msg_cb, msg)

    except ConnectionError:
        pass

    except Exception as e:
        mlog.error('connection loop error: %s', e, exc_info=e)

    finally:
        conn.close()


async def _endpoint_loop(msg_cb: MsgCb, endpoint: net.Endpoint):
    try:
        while True:
            msg_bytes, _ = await endpoint.receive()

            msg = _decode_msg(msg_bytes)
            if msg:
                await _notify_msg(msg_cb, msg)

    except ConnectionError:
        pass

    except Exception as e:
        mlog.error('endpoint loop error: %s', e, exc_info=e)

    finally:
        endpoint.close()


def _decode_msg(msg_bytes: util.Bytes) -> common.Msg | None:
    try:
        return encoder.msg_from_str(msg_bytes.decode('utf-8', 'replace'))

    except Exception as e:
        mlog.warning('decode message error: %s', e, exc_info=e)


async def _notify_msg(msg_cb: MsgCb, msg: common.Msg):
    try:
        await aio.call(msg_cb, msg)

    except Exception as e:
        mlog.warning('message callback error: %s', e, exc_info=e)


def _read_msg_bytes(buff: bytearray,
                    max_msg_size: int
                    ) -> util.Bytes | None:
    if buff.startswith(b'<'):
        msg_start = 0
        msg_end = buff.find(b'\n')
        if msg_end < 0:
            msg_end = len(buff)

        frame_end = msg_end + 1

    else:
        max_msg_size_digits = len(str(max_msg_size))

        sep = buff.find(b' ', 0, max_msg_size_digits + 1)
        if sep < 0:
            if len(buff) > max_msg_size_digits:
                raise Exception('invalid message size')

            return None

        msg_len = buff[:sep]
        if not msg_len.isdigit() or msg_len.startswith(b'0'):
            raise Exception('invalid message size')

        msg_start = sep + 1
        msg_end = msg_start + int(msg_len)
        frame_end = msg_end

    if msg_end - msg_start > max_msg_size:
        raise Exception('message size exceeds limit')

    if len(buff) < frame_end:
        return None

    msg_bytes = buff[msg_start:msg_end]
    del buff[:frame_end]
    return msg_bytes
