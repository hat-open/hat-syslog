"""Interface to SQLite database"""

from collections.abc import Iterable
from pathlib import Path
import logging
import sqlite3

from hat import aio
from hat import json

from hat.syslog.server import common


mlog: logging.Logger = logging.getLogger(__name__)
"""Module logger"""


async def create_database(path: Path) -> 'Database':
    """Create database"""
    db = Database()
    db._async_group = aio.Group()
    db._executor = aio.Executor(1, log_exceptions=False)
    db._conn = None

    async def close():
        conn, db._conn = db._conn, None
        try:
            if conn:
                await db._executor.spawn(_ext_close, conn)
                mlog.debug('database %s closed', path)

        finally:
            await db._executor.async_close()

    async def connect():
        db._conn = await db._executor.spawn(_ext_connect, path)

    db.async_group.spawn(aio.call_on_cancel, close)

    try:
        await aio.uncancellable(connect())

    except BaseException:
        await aio.uncancellable(db.async_close())
        raise

    mlog.debug('database %s opened', path)
    return db


class Database(aio.Resource):

    @property
    def async_group(self) -> aio.Group:
        """Async group"""
        return self._async_group

    async def get_first_id(self) -> int | None:
        """Get first entry id"""
        if not self._conn:
            raise ConnectionError('database closed')

        return await self._executor.spawn(_ext_fist_id, self._conn)

    async def get_last_id(self) -> int | None:
        """Get last entry id"""
        if not self._conn:
            raise ConnectionError('database closed')

        return await self._executor.spawn(_ext_last_id, self._conn)

    async def add_msgs(self,
                       msgs: Iterable[tuple[common.Timestamp, common.Msg]]
                       ) -> list[common.Entry]:
        """Add timestamped messages"""
        if not self._conn:
            raise ConnectionError('database closed')

        columns = ['entry_timestamp', 'facility', 'severity', 'version',
                   'msg_timestamp', 'hostname', 'app_name', 'procid', 'msgid',
                   'data', 'msg']

        values = [(entry_timestamp, msg.facility.value, msg.severity.value,
                   msg.version, msg.timestamp, msg.hostname, msg.app_name,
                   msg.procid, msg.msgid, _encode_data(msg.data), msg.msg)
                  for entry_timestamp, msg in msgs]

        entry_ids = await self._executor.spawn(_ext_insert, self._conn,
                                               columns, values)

        entries = [
            common.Entry(id=entry_id,
                         timestamp=entry_timestamp,
                         msg=msg)
            for entry_id, (entry_timestamp, msg) in zip(entry_ids, msgs)]

        mlog.debug("messages added to database (message count: %s)",
                   len(entries))
        return entries

    async def add_entries(self, entries: Iterable[common.Entry]):
        """Add entries"""
        if not self._conn:
            raise ConnectionError('database closed')

        columns = ['rowid', 'entry_timestamp', 'facility', 'severity',
                   'version', 'msg_timestamp', 'hostname', 'app_name',
                   'procid', 'msgid', 'data', 'msg']

        values = [(entry.id, entry.timestamp, entry.msg.facility.value,
                   entry.msg.severity.value, entry.msg.version,
                   entry.msg.timestamp, entry.msg.hostname, entry.msg.app_name,
                   entry.msg.procid, entry.msg.msgid,
                   _encode_data(entry.msg.data), entry.msg.msg)
                  for entry in entries]

        entry_ids = await self._executor.spawn(_ext_insert, self._conn,
                                               columns, values)

        mlog.debug("entries added to database (entry count: %s)",
                   len(entry_ids))

    async def query(self,
                    filter: common.Filter
                    ) -> list[common.Entry]:
        """Query entries that satisfy filter"""
        if not self._conn:
            raise ConnectionError('database closed')

        conditions = []
        args = {}

        if filter.last_id is not None:
            conditions.append('rowid <= :last_id')
            args['last_id'] = filter.last_id

        if filter.entry_timestamp_from is not None:
            conditions.append('entry_timestamp >= :entry_timestamp_from')
            # HACK optimization for rowid oredering (monotonic time assumed)
            conditions.append('rowid >= (SELECT rowid FROM log '
                              'WHERE entry_timestamp >= :entry_timestamp_from '
                              'ORDER BY entry_timestamp LIMIT 1)')
            args['entry_timestamp_from'] = filter.entry_timestamp_from

        if filter.entry_timestamp_to is not None:
            conditions.append('entry_timestamp <= :entry_timestamp_to')
            # HACK optimization for rowid oredering (monotonic time assumed)
            conditions.append('rowid <= (SELECT rowid FROM log '
                              'WHERE entry_timestamp <= :entry_timestamp_to '
                              'ORDER BY entry_timestamp DESC LIMIT 1)')
            args['entry_timestamp_to'] = filter.entry_timestamp_to

        if filter.facility:
            conditions.append('facility = :facility')
            args['facility'] = filter.facility.value

        if filter.severity:
            conditions.append('severity = :severity')
            args['severity'] = filter.severity.value

        if filter.hostname:
            conditions.append('hostname LIKE :hostname')
            args['hostname'] = f'%{filter.hostname}%'

        if filter.app_name:
            conditions.append('app_name LIKE :app_name')
            args['app_name'] = f'%{filter.app_name}%'

        if filter.procid:
            conditions.append('procid LIKE :procid')
            args['procid'] = f'%{filter.procid}%'

        if filter.msgid:
            conditions.append('msgid LIKE :msgid')
            args['msgid'] = f'%{filter.msgid}%'

        if filter.msg:
            conditions.append('msg LIKE :msg')
            args['msg'] = f'%{filter.msg}%'

        result = await self._executor.spawn(_ext_query, self._conn, conditions,
                                            args, filter.max_results)

        entries = [
            common.Entry(
                id=row['rowid'],
                timestamp=row['entry_timestamp'],
                msg=common.Msg(
                    facility=common.Facility(row['facility']),
                    severity=common.Severity(row['severity']),
                    version=row['version'],
                    timestamp=row['msg_timestamp'],
                    hostname=row['hostname'],
                    app_name=row['app_name'],
                    procid=row['procid'],
                    msgid=row['msgid'],
                    data=_decode_data(row['data']),
                    msg=row['msg']))
            for row in result]

        mlog.debug("query resulted with %s entries", len(entries))
        return entries

    async def delete(self, first_id: int):
        """Delete entries prior to first_id"""
        if not self._conn:
            raise ConnectionError('database closed')

        entry_count = await self._executor.spawn(_ext_delete, self._conn,
                                                 first_id)

        mlog.debug("deleted %s entries", entry_count)


def _encode_data(data):
    return json.encode(data) if data else None


def _decode_data(data_str):
    return json.decode(data_str) if data_str else None


_db_columns = (('entry_timestamp', 'REAL'),
               ('facility', 'INTEGER'),
               ('severity', 'INTEGER'),
               ('version', 'INTEGER'),
               ('msg_timestamp', 'REAL'),
               ('hostname', 'TEXT'),
               ('app_name', 'TEXT'),
               ('procid', 'TEXT'),
               ('msgid', 'TEXT'),
               ('data', 'TEXT'),
               ('msg', 'TEXT'))

_db_query_columns = ('rowid', *(name for name, _ in _db_columns))

_db_pragmas = """
    PRAGMA journal_mode = WAL;
    PRAGMA synchronous = NORMAL;
    """

_db_structure = f"""
    CREATE TABLE IF NOT EXISTS log (
        {', '.join(col_name + ' ' + col_type
                   for col_name, col_type in _db_columns)}
    );
    CREATE INDEX IF NOT EXISTS log_entry_timestamp_index ON log (
        entry_timestamp DESC)
    """


def _ext_connect(path: Path):
    path.parent.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(path, isolation_level=None)

    try:
        conn.executescript(_db_pragmas + _db_structure)

    except Exception:
        conn.close()
        raise

    return conn


def _ext_close(conn):
    conn.close()


def _ext_fist_id(conn):
    c = conn.execute("SELECT MIN(rowid) FROM log")

    result = c.fetchall()

    return result[0][0] if result else None


def _ext_last_id(conn):
    c = conn.execute("SELECT MAX(rowid) FROM log")

    result = c.fetchall()

    return result[0][0] if result else None


def _ext_delete(conn, first_id):
    cmd = "DELETE FROM log"
    args = {}

    if first_id is not None:
        cmd += " WHERE rowid < :first_id"
        args['first_id'] = first_id

    c = conn.execute(cmd, args)

    return c.rowcount


def _ext_insert(conn, columns, values):
    conn.execute("BEGIN")
    try:
        c = conn.executemany(
            f"INSERT INTO log ({', '.join(columns)}) "
            f"VALUES ({', '.join('?' * len(columns))})", values)
        conn.execute("COMMIT")

    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")

        raise

    rowcount = c.rowcount
    if rowcount < 1:
        return []

    last_id = _ext_last_id(conn)
    return range(last_id - rowcount + 1, last_id + 1)


def _ext_query(conn, conditions, args, max_results):
    cmd = f"SELECT {', '.join(_db_query_columns)} FROM log"

    if conditions:
        cmd += ' WHERE ' + ' AND '.join(conditions)

    cmd += ' ORDER BY rowid DESC'

    if max_results is not None:
        cmd += ' LIMIT :max_results'
        args = {**args, 'max_results': max_results}

    c = conn.execute(cmd, args)

    return [{k: v for k, v in zip(_db_query_columns, i)}
            for i in c.fetchall()]
