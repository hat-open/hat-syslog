"""Interface to SQLite database"""

from collections.abc import Collection
from pathlib import Path
import logging
import sqlite3

from hat import aio
from hat import json

from hat.syslog.server import common


mlog: logging.Logger = logging.getLogger(__name__)
"""Module logger"""


async def create_database(path: Path,
                          timeout: float = 5) -> 'Database':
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
        db._conn = await db._executor.spawn(_ext_connect, path, timeout)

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

        return await self._executor.spawn(_ext_first_id, self._conn)

    async def get_last_id(self) -> int | None:
        """Get last entry id"""
        if not self._conn:
            raise ConnectionError('database closed')

        return await self._executor.spawn(_ext_last_id, self._conn)

    async def add(self,
                  msgs: Collection[tuple[common.Timestamp, common.Msg]]
                  ) -> list[common.Entry]:
        """Add timestamped messages"""
        if not self._conn:
            raise ConnectionError('database closed')

        if not msgs:
            return []

        entries = await self._executor.spawn(_ext_add, self._conn, msgs)

        mlog.debug("messages added to database (message count: %s)",
                   len(entries))
        return entries

    async def query(self,
                    filter: common.Filter
                    ) -> list[common.Entry]:
        """Query entries that satisfy filter"""
        if not self._conn:
            raise ConnectionError('database closed')

        entries = await self._executor.spawn(_ext_query, self._conn, filter)

        mlog.debug("query resulted with %s entries", len(entries))
        return entries

    async def delete(self,
                     first_id: int,
                     archive_path: Path | None = None):
        """Delete entries prior to first_id

        If `archive_path` is set, deleted entries are also added to archive
        database at `archive_path` (database is created if it doesn't exist).

        """
        if not self._conn:
            raise ConnectionError('database closed')

        count = await self._executor.spawn(_ext_delete, self._conn, first_id,
                                           archive_path)

        if count:
            mlog.debug("deleted %s entries", count)


_db_column_name_types = (('entry_timestamp', 'REAL'),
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

_db_column_names = tuple(name for name, _ in _db_column_name_types)

_db_all_column_names = ('rowid', *_db_column_names)

_like_escape = '\\'


def _encode_data(data: common.Data | None) -> str | None:
    return json.encode(data) if data else None


def _decode_data(data_str: str | None) -> common.Data | None:
    return json.decode(data_str) if data_str else None


def _like_pattern(value: str) -> str:
    value = (value.replace(_like_escape, _like_escape * 2)
                  .replace('%', _like_escape + '%')
                  .replace('_', _like_escape + '_'))
    return f'%{value}%'


def _ext_connect(path: Path, timeout: float) -> sqlite3.Connection:
    path.parent.mkdir(exist_ok=True, parents=True)
    conn = sqlite3.connect(path,
                           timeout=timeout,
                           isolation_level=None)

    try:
        _ext_init_connection(conn)
        _ext_init_log(conn)
        _ext_init_meta(conn)

    except Exception:
        conn.close()
        raise

    return conn


def _ext_close(conn: sqlite3.Connection):
    conn.close()


def _ext_init_connection(conn: sqlite3.Connection):
    conn.execute('PRAGMA locking_mode = EXCLUSIVE')

    c = conn.execute('PRAGMA journal_mode = WAL')
    journal_mode = c.fetchone()[0]

    synchronous = 'NORMAL' if journal_mode == 'wal' else 'FULL'
    conn.execute(f'PRAGMA synchronous = {synchronous}')


def _ext_init_log(conn: sqlite3.Connection, schema: str = 'main'):
    columns_sql = ', '.join(f'{col_name} {col_type}'
                            for col_name, col_type in _db_column_name_types)
    conn.execute(f'CREATE TABLE IF NOT EXISTS {schema}.log ({columns_sql})')

    c = conn.execute(f'PRAGMA {schema}.table_info(log)')
    column_name_types = tuple((name, col_type)
                              for _, name, col_type, *_ in c.fetchall())
    if column_name_types != _db_column_name_types:
        raise Exception('invalid database structure')

    conn.execute(f'CREATE INDEX IF NOT EXISTS '
                 f'{schema}.log_entry_timestamp_index '
                 f'ON log (entry_timestamp DESC)')


def _ext_init_meta(conn: sqlite3.Connection):
    conn.execute('CREATE TABLE IF NOT EXISTS meta (unordered_id INTEGER)')

    c = conn.execute('SELECT unordered_id FROM meta')
    if c.fetchone() is None:
        unordered_id = _ext_last_unordered_id(conn, None)
        conn.execute('INSERT INTO meta (unordered_id) VALUES (?)',
                     (unordered_id, ))


def _ext_first_id(conn: sqlite3.Connection) -> int | None:
    c = conn.execute("SELECT MIN(rowid) FROM log")
    return c.fetchone()[0]


def _ext_last_id(conn: sqlite3.Connection) -> int | None:
    c = conn.execute("SELECT MAX(rowid) FROM log")
    return c.fetchone()[0]


def _ext_is_ordered(conn: sqlite3.Connection) -> bool:
    c = conn.execute(
        "SELECT NOT EXISTS (SELECT 1 FROM log "
        "                   WHERE rowid < (SELECT unordered_id FROM meta))")
    return bool(c.fetchone()[0])


def _ext_last_unordered_id(conn: sqlite3.Connection,
                           first_id: int | None
                           ) -> int | None:
    c = conn.execute(
        "SELECT MAX(id) "
        "FROM (SELECT rowid AS id, "
        "             entry_timestamp AS t, "
        "             LAG(entry_timestamp) OVER (ORDER BY rowid) AS prev_t "
        "      FROM log "
        "      WHERE rowid >= COALESCE(:first_id, "
        "                              (SELECT MIN(rowid) FROM log))) "
        "WHERE t < prev_t",
        {'first_id': first_id})
    return c.fetchone()[0]


def _ext_delete(conn: sqlite3.Connection,
                first_id: int,
                archive_path: Path | None
                ) -> int:
    if archive_path is not None:
        conn.execute("ATTACH DATABASE ? AS archive", (str(archive_path), ))

    try:
        conn.execute("BEGIN")
        try:
            if archive_path is not None:
                _ext_init_log(conn, 'archive')

                conn.execute(f"INSERT INTO archive.log "
                             f"({', '.join(_db_all_column_names)}) "
                             f"SELECT {', '.join(_db_all_column_names)} "
                             f"FROM main.log "
                             f"WHERE rowid < ?",
                             (first_id, ))

                conn.execute("DROP TABLE IF EXISTS archive.meta")

            c = conn.execute("DELETE FROM main.log WHERE rowid < ?",
                             (first_id, ))

            conn.execute("UPDATE main.meta SET unordered_id = NULL "
                         "WHERE NOT EXISTS (SELECT 1 FROM main.log)")

            conn.execute("COMMIT")

        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK")

            raise

    finally:
        if archive_path is not None:
            conn.execute("DETACH DATABASE archive")

    return c.rowcount


def _ext_add(conn: sqlite3.Connection,
             msgs: Collection[tuple[common.Timestamp, common.Msg]]
             ) -> list[common.Entry]:
    rows = ((entry_timestamp,
             msg.facility.value,
             msg.severity.value,
             msg.version,
             msg.timestamp,
             msg.hostname,
             msg.app_name,
             msg.procid,
             msg.msgid,
             _encode_data(msg.data),
             msg.msg)
            for entry_timestamp, msg in msgs)

    conn.execute("BEGIN")
    try:
        last_id = _ext_last_id(conn)
        conn.executemany(f"INSERT INTO log ({', '.join(_db_column_names)}) "
                         f"VALUES ({', '.join('?' * len(_db_column_names))})",
                         rows)

        unordered_id = _ext_last_unordered_id(conn, last_id)
        if unordered_id is not None:
            conn.execute("UPDATE meta SET unordered_id = ?", (unordered_id, ))

        conn.execute("COMMIT")

    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")

        raise

    first_id = last_id + 1 if last_id is not None else 1

    return [common.Entry(id=entry_id,
                         timestamp=entry_timestamp,
                         msg=msg)
            for entry_id, (entry_timestamp, msg) in enumerate(msgs, first_id)]


def _ext_query(conn: sqlite3.Connection,
               filter: common.Filter
               ) -> list[common.Entry]:
    ordered = _ext_is_ordered(conn)
    conditions = []
    args = {}

    if filter.last_id is not None:
        conditions.append('rowid <= :last_id')
        args['last_id'] = filter.last_id

    if filter.entry_timestamp_from is not None:
        conditions.append('entry_timestamp >= :entry_timestamp_from')
        args['entry_timestamp_from'] = filter.entry_timestamp_from

        if ordered:
            conditions.append(
                'rowid >= (SELECT MIN(rowid) FROM log '
                '          WHERE entry_timestamp = '
                '                (SELECT MIN(entry_timestamp) FROM log '
                '                 WHERE entry_timestamp >= '
                '                       :entry_timestamp_from))')

    if filter.entry_timestamp_to is not None:
        conditions.append('entry_timestamp <= :entry_timestamp_to')
        args['entry_timestamp_to'] = filter.entry_timestamp_to

        if ordered:
            conditions.append(
                'rowid <= (SELECT MAX(rowid) FROM log '
                '          WHERE entry_timestamp = '
                '                (SELECT MAX(entry_timestamp) FROM log '
                '                 WHERE entry_timestamp <= '
                '                       :entry_timestamp_to))')

    for name in ['facility', 'severity']:
        value = getattr(filter, name)
        if value is None:
            continue

        conditions.append(f'{name} = :{name}')
        args[name] = value.value

    for name in ['hostname', 'app_name', 'procid', 'msgid', 'msg']:
        value = getattr(filter, name)
        if value is None:
            continue

        conditions.append(f"{name} LIKE :{name} ESCAPE '{_like_escape}'")
        args[name] = _like_pattern(value)

    cmd = f"SELECT {', '.join(_db_all_column_names)} FROM log"

    if conditions:
        cmd += ' WHERE ' + ' AND '.join(conditions)

    cmd += ' ORDER BY rowid DESC'

    if filter.max_results is not None:
        cmd += ' LIMIT :max_results'
        args['max_results'] = filter.max_results

    c = conn.execute(cmd, args)

    return [
        common.Entry(id=entry_id,
                     timestamp=entry_timestamp,
                     msg=common.Msg(facility=common.Facility(facility),
                                    severity=common.Severity(severity),
                                    version=version,
                                    timestamp=msg_timestamp,
                                    hostname=hostname,
                                    app_name=app_name,
                                    procid=procid,
                                    msgid=msgid,
                                    data=_decode_data(data),
                                    msg=msg))
        for (entry_id,
             entry_timestamp,
             facility,
             severity,
             version,
             msg_timestamp,
             hostname,
             app_name,
             procid,
             msgid,
             data,
             msg) in c]
