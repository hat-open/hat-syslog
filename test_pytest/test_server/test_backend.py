import time

import pytest

from hat import aio

from hat.syslog.server import common
import hat.syslog.server.backend


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / 'syslog.db'


@pytest.fixture
async def create_backend(db_path):
    backends = []

    async def create_backend(path=db_path,
                             low_size=50,
                             high_size=100,
                             enable_archive=False,
                             entries_cb=None,
                             delete_cb=None,
                             register_delay=0,
                             **kwargs):
        backend = await hat.syslog.server.backend.create_backend(
            path=path,
            low_size=low_size,
            high_size=high_size,
            enable_archive=enable_archive,
            entries_cb=entries_cb,
            delete_cb=delete_cb,
            register_delay=register_delay,
            **kwargs)
        backends.append(backend)
        return backend

    yield create_backend

    for backend in backends:
        await backend.async_close()


@pytest.fixture
def create_msg():
    counter = 0

    def create_msg():
        nonlocal counter
        counter += 1
        return common.Msg(facility=common.Facility.USER,
                          severity=common.Severity.ERROR,
                          version=1,
                          timestamp=time.time(),
                          hostname='host',
                          app_name='app',
                          procid='1234',
                          msgid='msgid',
                          data=None,
                          msg=f'message no {counter}')

    return create_msg


async def test_register(create_backend, create_msg):
    entry_queue = aio.Queue()
    backend = await create_backend(entries_cb=entry_queue.put_nowait)

    assert backend.first_id is None
    assert backend.last_id is None

    for i in range(10):
        timestamp = time.time()
        msg = create_msg()
        await backend.register(timestamp, msg)

        entries = await entry_queue.get()
        entry = entries[0]
        assert entry.id == i + 1
        assert entry.timestamp == timestamp
        assert entry.msg == msg
        assert backend.first_id == 1
        assert backend.last_id == entry.id


@pytest.mark.parametrize("register_delay, register_queue_threshold",
                         [(0.01, 100),
                          (1, 10)])
async def test_register_batch(create_backend, create_msg, register_delay,
                              register_queue_threshold):
    entry_queue = aio.Queue()
    backend = await create_backend(
        entries_cb=entry_queue.put_nowait,
        register_delay=register_delay,
        register_queue_threshold=register_queue_threshold)

    size = 100
    for i in range(size):
        await backend.register(time.time(), create_msg())

    entries = []
    while len(entries) != size:
        entries += await entry_queue.get()
    assert entry_queue.empty()


async def test_cleanup(create_backend, create_msg, db_path):
    delete_queue = aio.Queue()

    def on_delete():
        delete_queue.put_nowait(None)

    backend = await create_backend(low_size=50,
                                   high_size=100,
                                   delete_cb=on_delete)

    for _ in range(101):
        await backend.register(time.time(), create_msg())

    await delete_queue.get()

    assert backend.first_id == 52
    assert backend.last_id == 101
    assert len(await backend.query(common.Filter())) == 50
    assert not db_path.with_suffix('.db.1').exists()


async def test_archive(create_backend, create_msg, db_path):
    entry_queue = aio.Queue()
    delete_queue = aio.Queue()

    def on_delete():
        delete_queue.put_nowait(None)

    backend = await create_backend(low_size=50,
                                   high_size=100,
                                   enable_archive=True,
                                   entries_cb=entry_queue.put_nowait,
                                   delete_cb=on_delete)

    for _ in range(101):
        await backend.register(time.time(), create_msg())

    entries = []
    while len(entries) != 101:
        entries = await entry_queue.get() + entries

    await delete_queue.get()
    await backend.async_close()

    archive = await create_backend(path=db_path.with_suffix('.db.1'))
    assert await archive.query(common.Filter()) == entries[50:]


async def test_persistence(create_backend, create_msg):
    entry_queue = aio.Queue()
    backend = await create_backend(entries_cb=entry_queue.put_nowait)

    size = 100
    for _ in range(size):
        await backend.register(time.time(), create_msg())

    entries = []
    while len(entries) != size:
        entries = await entry_queue.get() + entries

    await backend.async_close()

    backend = await create_backend()
    assert backend.first_id == entries[-1].id
    assert backend.last_id == entries[0].id
    assert await backend.query(common.Filter()) == entries


async def test_create_unique_archive(create_backend, create_msg, db_path):
    low_size = 1
    high_size = 2

    delete_queue = aio.Queue()

    def on_delete():
        delete_queue.put_nowait(None)

    backend = await create_backend(low_size=low_size,
                                   high_size=high_size,
                                   enable_archive=True,
                                   delete_cb=on_delete)

    assert db_path.exists()
    assert not db_path.with_suffix('.db.1').exists()

    for i in range(high_size + 1):
        await backend.register(time.time(), create_msg())

    await delete_queue.get()

    assert db_path.exists()
    assert db_path.with_suffix('.db.1').exists()
    assert backend.last_id - backend.first_id + 1 == low_size

    for i in range(high_size + 1 - low_size):
        await backend.register(time.time(), create_msg())

    await delete_queue.get()

    assert db_path.exists()
    assert db_path.with_suffix('.db.1').exists()
    assert db_path.with_suffix('.db.2').exists()
    assert backend.last_id - backend.first_id + 1 == low_size

    db_path.with_suffix('.db.1').unlink()
    for i in range(high_size + 1 - low_size):
        await backend.register(time.time(), create_msg())

    await delete_queue.get()

    assert db_path.exists()
    assert not db_path.with_suffix('.db.1').exists()
    assert db_path.with_suffix('.db.2').exists()
    assert db_path.with_suffix('.db.3').exists()
    assert backend.last_id - backend.first_id + 1 == low_size
