import inspect
import logging
import os
import socket
import subprocess
import threading
import traceback

import pytest

from hat import aio
from hat import util

from hat.syslog.server import common
import hat.syslog.handler
import hat.syslog.server.syslog


unix_only = pytest.mark.skipif(not hasattr(socket, 'AF_UNIX'),
                               reason='unix domain sockets not available')


@pytest.fixture(params=['tcp',
                        'tcp+tls',
                        'udp',
                        pytest.param('unix', marks=unix_only),
                        pytest.param('unix+tls', marks=unix_only),
                        pytest.param('unixgram', marks=unix_only)])
def syslog_address(request, tmp_path):
    if request.param in ('tcp', 'tcp+tls'):
        return f'{request.param}://127.0.0.1:{util.get_unused_tcp_port()}'

    if request.param == 'udp':
        return f'udp://127.0.0.1:{util.get_unused_udp_port()}'

    return f'{request.param}:{tmp_path / "syslog.sock"}'


@pytest.fixture(scope="session")
def pem_path(tmp_path_factory):
    path = tmp_path_factory.mktemp('syslog') / 'pem'
    subprocess.run(['openssl', 'req', '-batch', '-x509', '-noenc',
                    '-newkey', 'rsa:2048',
                    '-days', '1',
                    '-keyout', str(path),
                    '-out', str(path)],
                   stderr=subprocess.DEVNULL,
                   check=True)
    return path


@pytest.fixture
def create_syslog_server(syslog_address, pem_path):

    async def create_syslog_server(msg_cb):
        return await hat.syslog.server.syslog.create_syslog_server(
            addr=common.parse_address(syslog_address),
            msg_cb=msg_cb,
            cert_path=pem_path)

    return create_syslog_server


@pytest.fixture
async def message_queue(create_syslog_server):
    queue = aio.Queue()
    server = await create_syslog_server(queue.put_nowait)

    try:
        yield queue

    finally:
        await server.async_close()


@pytest.fixture
def logger(syslog_address):
    handler = hat.syslog.handler.SyslogHandler(addr=syslog_address,
                                               queue_size=10,
                                               reconnect_delay=0.001)
    handler.setLevel('DEBUG')
    logger = logging.getLogger('test_syslog.syslog')
    logger.propagate = False
    logger.setLevel('DEBUG')
    logger.addHandler(handler)

    try:
        yield logger

    finally:
        logger.removeHandler(handler)
        handler.close()


async def test_msg(message_queue, logger):
    logger.info('for your information')
    lineno = inspect.currentframe().f_lineno - 1
    msg = await message_queue.get()

    assert msg.facility == common.Facility.USER
    assert msg.severity == common.Severity.INFORMATIONAL
    assert msg.version == 1
    assert msg.hostname == socket.gethostname()

    assert int(msg.procid) == os.getpid()
    assert msg.msgid == logger.name
    assert msg.msg == 'for your information'

    hat_data = msg.data['hat@1']
    assert hat_data['name'] == logger.name
    assert int(hat_data['thread']) == threading.current_thread().ident
    assert hat_data['funcName'] == 'test_msg'
    assert int(hat_data['lineno']) == lineno
    assert 'exc_info' not in hat_data


async def test_exc_info(message_queue, logger):
    try:
        raise Exception('Exception!')

    except Exception as e:
        logger.error('an exception occured: %s', e, exc_info=e)
        exc_info_exp = traceback.format_exc().rstrip('\n')

    msg = await message_queue.get()
    assert msg.data['hat@1']['exc_info'] == exc_info_exp
    assert msg.msg == 'an exception occured: Exception!'
