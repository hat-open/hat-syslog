import datetime
import os
import socket
import sqlite3

import pytest

from hat.syslog.server import common
import hat.syslog.server.database


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / 'syslog.db'


@pytest.fixture
def timestamp():
    dt = datetime.datetime.now(tz=datetime.timezone.utc)
    return dt.timestamp()


@pytest.fixture
def create_msg(timestamp):
    counter = 0

    def create_msg(facility=common.Facility.USER,
                   severity=common.Severity.ERROR,
                   hostname=socket.gethostname(),
                   app_name=pytest.__file__,
                   procid=os.getpid()):
        nonlocal counter
        counter += 1
        return common.Msg(facility=facility,
                          severity=severity,
                          version=1,
                          timestamp=timestamp,
                          hostname=hostname,
                          app_name=app_name,
                          procid=str(procid),
                          msgid='test_syslog.backend',
                          data="",
                          msg=f'message no {counter}')

    return create_msg


async def test_create(db_path):
    assert not db_path.exists()
    db = await hat.syslog.server.database.create_database(db_path, False)
    assert db_path.exists()
    await db.async_close()
    assert db_path.exists()


async def test_add_msgs(db_path, timestamp, create_msg):
    db = await hat.syslog.server.database.create_database(db_path, False)

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id is None
    assert last_id is None

    msgs = []
    entries = await db.add_msgs(msgs)
    assert entries == []

    msgs = [create_msg() for i in range(10)]
    entries = await db.add_msgs([(timestamp, msg) for msg in msgs])

    assert len(entries) == len(msgs)
    assert [entry.msg for entry in entries] == msgs

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[0].id
    assert last_id == entries[-1].id

    await db.async_close()

    db = await hat.syslog.server.database.create_database(db_path, False)

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[0].id
    assert last_id == entries[-1].id

    await db.async_close()


async def test_delete(db_path, timestamp, create_msg):
    db = await hat.syslog.server.database.create_database(db_path, False)

    msgs = [create_msg() for i in range(10)]
    entries = await db.add_msgs([(timestamp, msg) for msg in msgs])

    await db.delete(entries[0].id)

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[0].id
    assert last_id == entries[-1].id

    await db.delete(entries[-1].id)

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[-1].id
    assert last_id == entries[-1].id

    msgs = [create_msg() for i in range(10)]
    new_entries = await db.add_msgs([(timestamp, msg) for msg in msgs])
    entries = [entries[-1], *new_entries]

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[0].id
    assert last_id == entries[-1].id

    await db.delete(entries[-1].id + 1)

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id is None
    assert last_id is None

    msgs = [create_msg() for i in range(10)]
    entries = await db.add_msgs([(timestamp, msg) for msg in msgs])

    first_id = await db.get_first_id()
    last_id = await db.get_last_id()
    assert first_id == entries[0].id
    assert last_id == entries[-1].id

    await db.async_close()


async def test_add_entries(db_path, timestamp, create_msg):
    archive_path = db_path.with_suffix('.archive.db')
    db = await hat.syslog.server.database.create_database(
        archive_path, False)

    msgs = [create_msg() for i in range(10)]
    entries = [common.Entry(id=10 + i, timestamp=timestamp, msg=msg)
               for i, msg in enumerate(msgs)]
    await db.add_entries(entries)
    await db.async_close()

    db = await hat.syslog.server.database.create_database(
        archive_path, False)
    assert await db.get_first_id() == 10
    assert await db.get_last_id() == 19
    result = await db.query(common.Filter())
    assert [entry.id for entry in result] == list(range(19, 9, -1))
    assert [entry.msg for entry in reversed(result)] == msgs
    await db.async_close()


async def test_add_entries_transaction(db_path, timestamp, create_msg):
    db = await hat.syslog.server.database.create_database(db_path, False)

    msgs = [create_msg() for i in range(10)]
    entries = [common.Entry(id=10 + i, timestamp=timestamp, msg=msg)
               for i, msg in enumerate(msgs)]
    statements = []
    await db._async_group.spawn(
        db._executor, db._conn.set_trace_callback, statements.append)
    await db.add_entries(entries)
    await db._async_group.spawn(
        db._executor, db._conn.set_trace_callback, None)
    assert statements.count('BEGIN') == 1
    assert statements.count('COMMIT') == 1

    dup_msgs = [create_msg() for i in range(5)]
    dup_entries = [common.Entry(id=i, timestamp=timestamp, msg=msg)
                   for i, msg in enumerate(dup_msgs, start=15)]
    with pytest.raises(sqlite3.IntegrityError):
        await db.add_entries(dup_entries)
    assert await db.get_first_id() == 10
    assert await db.get_last_id() == 19
    result = await db.query(common.Filter())
    assert [entry.id for entry in result] == list(range(19, 9, -1))
    await db.async_close()
