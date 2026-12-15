import time

import pytest

from hat.syslog.server import common
import hat.syslog.server.database


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / 'syslog.db'


@pytest.fixture
def create_msg():
    counter = 0

    def create_msg(facility=common.Facility.USER,
                   severity=common.Severity.ERROR,
                   hostname='host',
                   app_name='app',
                   procid='1234'):
        nonlocal counter
        counter += 1
        return common.Msg(facility=facility,
                          severity=severity,
                          version=1,
                          timestamp=time.time(),
                          hostname=hostname,
                          app_name=app_name,
                          procid=procid,
                          msgid='msgid',
                          data=None,
                          msg=f'message no {counter}')

    return create_msg


async def get_ids(db):
    return await db.get_first_id(), await db.get_last_id()


async def test_create(db_path):
    assert not db_path.exists()
    db = await hat.syslog.server.database.create_database(db_path)
    assert db_path.exists()
    await db.async_close()
    assert db_path.exists()


async def test_add(db_path, create_msg):
    db = await hat.syslog.server.database.create_database(db_path)
    assert await get_ids(db) == (None, None)
    assert await db.add([]) == []

    msgs = [create_msg() for i in range(10)]
    entries = await db.add([(time.time(), msg) for msg in msgs])
    assert [entry.msg for entry in entries] == msgs
    assert await get_ids(db) == (entries[0].id, entries[-1].id)

    await db.async_close()

    db = await hat.syslog.server.database.create_database(db_path)
    assert await get_ids(db) == (entries[0].id, entries[-1].id)

    await db.async_close()


async def test_delete(db_path, create_msg):
    db = await hat.syslog.server.database.create_database(db_path)

    msgs = [create_msg() for i in range(10)]
    entries = await db.add([(time.time(), msg) for msg in msgs])

    await db.delete(entries[0].id)
    assert await get_ids(db) == (entries[0].id, entries[-1].id)

    await db.delete(entries[-1].id)
    assert await get_ids(db) == (entries[-1].id, entries[-1].id)

    msgs = [create_msg() for i in range(10)]
    new_entries = await db.add([(time.time(), msg) for msg in msgs])
    assert await get_ids(db) == (entries[-1].id, new_entries[-1].id)

    await db.delete(new_entries[-1].id + 1)
    assert await get_ids(db) == (None, None)

    msgs = [create_msg() for i in range(10)]
    entries = await db.add([(time.time(), msg) for msg in msgs])
    assert await get_ids(db) == (entries[0].id, entries[-1].id)

    await db.async_close()


@pytest.mark.parametrize("filter, exp_indexes", [
    (common.Filter(), [2, 1, 0]),
    (common.Filter(max_results=2), [2, 1]),
    (common.Filter(last_id=2), [1, 0]),
    (common.Filter(facility=common.Facility.KERNEL), [0]),
    (common.Filter(severity=common.Severity.DEBUG), [1]),
    (common.Filter(hostname='host2'), [1]),
    (common.Filter(hostname='HOST'), [2, 1, 0]),
    (common.Filter(app_name='app3'), [2]),
    (common.Filter(procid='1'), [0]),
    (common.Filter(msgid='msgid'), [2, 1, 0]),
    (common.Filter(msg='no 2'), [1]),
    (common.Filter(msg='xyz'), []),
])
async def test_query(db_path, create_msg, filter, exp_indexes):
    db = await hat.syslog.server.database.create_database(db_path)

    msgs = [create_msg(facility=common.Facility.KERNEL,
                       hostname='host1',
                       app_name='app1',
                       procid='1'),
            create_msg(severity=common.Severity.DEBUG,
                       hostname='host2',
                       app_name='app2',
                       procid='2'),
            create_msg(hostname='host3',
                       app_name='app3',
                       procid='3')]
    entries = await db.add([(time.time(), msg) for msg in msgs])

    result = await db.query(filter)
    assert result == [entries[i] for i in exp_indexes]

    await db.async_close()


@pytest.mark.parametrize("timestamp_from, timestamp_to, exp_timestamps", [
    (10, None, [30, 30, 20, 20, 10, 10]),
    (20, None, [30, 30, 20, 20]),
    (30, None, [30, 30]),
    (None, 10, [10, 10]),
    (None, 20, [20, 20, 10, 10]),
    (None, 30, [30, 30, 20, 20, 10, 10]),
    (20, 20, [20, 20]),
    (10, 30, [30, 30, 20, 20, 10, 10]),
])
async def test_query_on_timestamp(db_path, create_msg, timestamp_from,
                                  timestamp_to, exp_timestamps):
    db = await hat.syslog.server.database.create_database(db_path)

    await db.add([(entry_timestamp, create_msg())
                  for entry_timestamp in [10, 10, 20, 20, 30, 30]])

    result = await db.query(common.Filter(entry_timestamp_from=timestamp_from,
                                          entry_timestamp_to=timestamp_to))
    assert [entry.timestamp for entry in result] == exp_timestamps

    await db.async_close()
