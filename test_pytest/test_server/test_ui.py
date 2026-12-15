import time

import pytest

from hat import aio
from hat import util
from hat.drivers import juggler
from hat.drivers import net

from hat.syslog.server import common
from hat.syslog.server import encoder
import hat.syslog.server.backend
import hat.syslog.server.ui


max_results_limit = 200

default_filter_json = encoder.filter_to_json(
    common.Filter(max_results=max_results_limit))


@pytest.fixture
def port():
    return util.get_unused_tcp_port()


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / 'syslog.db'


@pytest.fixture
def web_servers():
    return set()


@pytest.fixture
async def backend(db_path, web_servers):

    def on_entries(entries):
        for web_server in web_servers:
            web_server.notify_entries(entries)

    backend = await hat.syslog.server.backend.create_backend(
        path=db_path,
        low_size=1000,
        high_size=0,
        enable_archive=False,
        entries_cb=on_entries,
        register_delay=0,
        register_queue_size=1,
        register_queue_threshold=1)

    yield backend

    await backend.async_close()


@pytest.fixture
async def server(port, backend, web_servers):
    server = await hat.syslog.server.ui.create_web_server(
        f'http://127.0.0.1:{port}', backend,
        max_results_limit=max_results_limit,
        autoflush_delay=0)
    web_servers.add(server)

    yield server

    await server.async_close()


@pytest.fixture
async def create_client(port):
    clients = []

    async def create_client():
        client = await juggler.connect(net.TcpAddress('127.0.0.1', port))
        clients.append(client)
        return client

    yield create_client

    for client in clients:
        await client.async_close()


@pytest.fixture
def create_msg():
    counter = 0

    def create_msg():
        nonlocal counter
        counter += 1
        return common.Msg(facility=common.Facility.USER,
                          severity=common.Severity.INFORMATIONAL,
                          version=1,
                          timestamp=time.time(),
                          hostname=None,
                          app_name=None,
                          procid=None,
                          msgid='msgid',
                          data=None,
                          msg=f'message no {counter}')

    return create_msg


async def wait_state(client, condition):
    change_queue = aio.Queue()

    with client.state.register_change_cb(change_queue.put_nowait):
        while not condition(client.state.data):
            await change_queue.get()


async def wait_initial_state(client):
    await wait_state(client, lambda state: state is not None)


@pytest.mark.parametrize("client_count", [1, 2, 5])
async def test_initial_state(server, create_client, client_count):
    clients = [await create_client() for _ in range(client_count)]

    for client in clients:
        await wait_initial_state(client)
        assert client.state.data == {'filter': default_filter_json,
                                     'entries': []}


async def test_register_entry(server, backend, create_client, create_msg):
    client = await create_client()

    await wait_initial_state(client)
    assert client.state.data == {'filter': default_filter_json,
                                 'entries': []}

    change_queue = aio.Queue()
    client.state.register_change_cb(change_queue.put_nowait)

    for i in range(10):
        msg = create_msg()
        await backend.register(time.time(), msg)

        state = await change_queue.get()

        assert state['filter'] == default_filter_json
        assert len(state['entries']) == i + 1
        assert state['entries'][0]['msg'] == encoder.msg_to_json(msg)
        assert state['first_id'] == 1
        assert state['last_id'] == i + 1


@pytest.mark.parametrize("entries_count", [1, 5, 100, 1000])
async def test_preregistered_entries(server, backend, create_client,
                                     create_msg, entries_count):
    for _ in range(entries_count):
        await backend.register(time.time(), create_msg())

    client = await create_client()

    await wait_state(client, lambda state: (state is not None and
                                            state.get('last_id') ==
                                            entries_count))

    state = client.state.data
    assert state['filter'] == default_filter_json
    assert len(state['entries']) == min(entries_count, max_results_limit)
    assert state['first_id'] == 1


async def test_change_filter(server, create_client):
    client = await create_client()

    await wait_initial_state(client)
    assert client.state.data == {'filter': default_filter_json,
                                 'entries': []}

    change_queue = aio.Queue()
    client.state.register_change_cb(change_queue.put_nowait)

    new_filter = common.Filter(
        max_results=max_results_limit * 2,
        hostname='hostname abc',
        msg='msg abc')
    new_filter_json = encoder.filter_to_json(new_filter)

    await client.send('filter', new_filter_json)

    state = await change_queue.get()

    assert state == {
        'filter': dict(new_filter_json, max_results=max_results_limit),
        'entries': []}
