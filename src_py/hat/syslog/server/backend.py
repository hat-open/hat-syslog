"""Backend implementation"""

from pathlib import Path
import asyncio
import contextlib
import logging
import typing

from hat import aio

from hat.syslog.server import common
from hat.syslog.server import database


mlog: logging.Logger = logging.getLogger(__name__)
"""Module logger"""

EntriesCb: typing.TypeAlias = aio.AsyncCallable[[list[common.Entry]], None]
"""New entries callback"""

DeleteCb: typing.TypeAlias = aio.AsyncCallable[[], None]
"""Delete callback"""


async def create_backend(path: Path,
                         low_size: int,
                         high_size: int,
                         enable_archive: bool,
                         entries_cb: EntriesCb | None = None,
                         delete_cb: DeleteCb | None = None,
                         register_delay: float = 0.1,
                         register_queue_size: int = 1024,
                         register_queue_threshold: int = 128,
                         cleanup_max_entries: int = 8192
                         ) -> 'Backend':
    """Create backend"""
    backend = Backend()
    backend._path = path
    backend._low_size = low_size
    backend._high_size = high_size
    backend._enable_archive = enable_archive
    backend._entries_cb = entries_cb
    backend._delete_cb = delete_cb
    backend._register_delay = register_delay
    backend._register_queue_threshold = register_queue_threshold
    backend._cleanup_max_entries = cleanup_max_entries
    backend._msg_queue = aio.Queue(register_queue_size)
    backend._msg_queue_event = asyncio.Event()
    backend._cleanup_event = asyncio.Event()
    backend._lock = asyncio.Lock()
    backend._async_group = aio.Group()

    backend._executor = aio.Executor(1, log_exceptions=False)
    backend.async_group.spawn(aio.call_on_cancel,
                              backend._executor.async_close)

    try:
        backend._db = await database.create_database(path)
        backend.async_group.spawn(aio.call_on_cancel, backend._db.async_close)

        backend._first_id = await backend._db.get_first_id()
        backend._last_id = await backend._db.get_last_id()

        backend.async_group.spawn(backend._process_loop)
        backend.async_group.spawn(backend._cleanup_loop)

    except BaseException:
        await aio.uncancellable(backend.async_close())
        raise

    mlog.debug("backend created (first_id: %s, last_id: %s)",
               backend._first_id, backend._last_id)

    return backend


class Backend(aio.Resource):

    @property
    def async_group(self) -> aio.Group:
        """Async group"""
        return self._async_group

    @property
    def first_id(self) -> int | None:
        """First entry id"""
        return self._first_id

    @property
    def last_id(self) -> int | None:
        """Last entry id"""
        return self._last_id

    async def register(self,
                       timestamp: common.Timestamp,
                       msg: common.Msg):
        """Register message"""
        await self._msg_queue.put((timestamp, msg))

        if self._msg_queue.qsize() >= self._register_queue_threshold:
            self._msg_queue_event.set()

    async def query(self,
                    filter: common.Filter
                    ) -> list[common.Entry]:
        """Query entries"""
        return await self._db.query(filter)

    async def _process_loop(self):
        try:
            while True:
                msgs = await self._get_msgs()

                entries = await self._add_msgs(msgs)

                if self._entries_cb:
                    try:
                        await aio.call(self._entries_cb, entries[::-1])

                    except Exception as e:
                        mlog.warning("entries callback error: %s",
                                     e, exc_info=e)

                if self._check_cleanup():
                    self._cleanup_event.set()

        except Exception as e:
            mlog.warning("process loop error: %s", e, exc_info=e)

        finally:
            self.close()
            self._msg_queue.close()

    async def _cleanup_loop(self):
        try:
            while True:
                while not self._check_cleanup():
                    self._cleanup_event.clear()
                    await self._cleanup_event.wait()

                mlog.debug("cleanup started (first_id: %s, last_id: %s)",
                           self._first_id, self._last_id)

                await self._cleanup()

                mlog.debug("cleanup finished (first_id: %s, last_id: %s)",
                           self._first_id, self._last_id)

                if self._delete_cb:
                    try:
                        await aio.call(self._delete_cb)

                    except Exception as e:
                        mlog.warning("delete callback error: %s",
                                     e, exc_info=e)

        except Exception as e:
            mlog.warning("cleanup loop error: %s", e, exc_info=e)

        finally:
            self.close()

    async def _get_msgs(self) -> list[tuple[common.Timestamp, common.Msg]]:
        msgs = [await self._msg_queue.get()]

        if self._msg_queue.qsize() + 1 < self._register_queue_threshold:
            with contextlib.suppress(asyncio.TimeoutError):
                await aio.wait_for(self._msg_queue_event.wait(),
                                   self._register_delay)

        self._msg_queue_event.clear()

        while not self._msg_queue.empty():
            msgs.append(self._msg_queue.get_nowait())

        return msgs

    async def _add_msgs(self,
                        msgs: list[tuple[common.Timestamp, common.Msg]]
                        ) -> list[common.Entry]:
        async with self._lock:
            entries = await self._db.add(msgs)

            if self._first_id is None:
                self._first_id = entries[0].id
            self._last_id = entries[-1].id

        return entries

    async def _cleanup(self):
        last_id = self._last_id

        archive_path = (
            await self._executor.spawn(_ext_get_new_archive_path, self._path)
            if self._enable_archive else None)

        if archive_path:
            mlog.debug("archiving entries to %s", archive_path)

        while (self._first_id is not None and
               last_id - self._first_id + 1 > self._low_size):
            first_id = min(
                self._first_id + self._cleanup_max_entries,
                last_id - self._low_size + 1)

            async with self._lock:
                await self._db.delete(first_id, archive_path)

                self._first_id = await self._db.get_first_id()
                if self._first_id is None:
                    self._last_id = None

    def _check_cleanup(self) -> bool:
        if self._first_id is None or self._high_size <= 0:
            return False

        size = self._last_id - self._first_id + 1
        return size > max(self._high_size, self._low_size)


def _ext_get_new_archive_path(db_path: Path) -> Path:
    indexes = [int(path.suffix[1:]) for path in db_path.parent.iterdir()
               if path.stem == db_path.name and path.suffix[1:].isdecimal()]
    index = max(indexes, default=0) + 1
    return db_path.with_suffix(f'{db_path.suffix}.{index}')
