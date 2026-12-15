"""Web server implementation"""

import asyncio
import contextlib
import importlib
import itertools
import logging
import urllib

import aiohttp.web

from hat import aio
from hat import json
from hat.drivers import juggler
from hat.drivers import net

from hat.syslog.server import common
from hat.syslog.server import encoder
import hat.syslog.server.backend


mlog: logging.Logger = logging.getLogger(__name__)
"""Module logger"""

max_results_limit: int = 200
"""Max results limit"""

autoflush_delay: float = 0.2
"""Juggler autoflush delay"""

default_filter = common.Filter(max_results=max_results_limit)
"""Default filter"""


async def create_web_server(addr: str,
                            backend: hat.syslog.server.backend.Backend
                            ) -> 'WebServer':
    """Create web server"""
    srv = WebServer()
    srv._backend = backend
    srv._locks = {}
    srv._filters = {}

    exit_stack = contextlib.ExitStack()
    try:
        ui_path = exit_stack.enter_context(
            importlib.resources.as_file(
                importlib.resources.files(__package__) / 'ui'))

        additional_routes = [aiohttp.web.get('/backup', srv._backup_handler)]

        url = urllib.parse.urlparse(addr)
        srv._srv = await juggler.listen(addr=net.TcpAddress(url.hostname,
                                                            url.port),
                                        connection_cb=srv._on_connection,
                                        request_cb=srv._on_request,
                                        static_dir=ui_path,
                                        autoflush_delay=autoflush_delay,
                                        additional_routes=additional_routes)

        try:
            srv.async_group.spawn(aio.call_on_cancel, exit_stack.close)

        except BaseException:
            await aio.uncancellable(srv.async_close())
            raise

    except BaseException:
        exit_stack.close()
        raise

    mlog.debug("web server listening on %s", addr)
    return srv


class WebServer(aio.Resource):

    @property
    def async_group(self) -> aio.Group:
        """Async group"""
        return self._srv.async_group

    async def _on_connection(self, conn):
        try:
            mlog.debug("new connection")

            self._locks[conn] = asyncio.Lock()
            self._filters[conn] = default_filter

            change_queue = aio.Queue()
            with self._backend.register_change_cb(change_queue.put_nowait):
                async with self._locks[conn]:
                    prev_filter = self._filters[conn]
                    prev_filter_json = encoder.filter_to_json(prev_filter)

                    entries = await self._backend.query(prev_filter)
                    entries_json = [encoder.entry_to_json(entry)
                                    for entry in entries]

                    conn.state.set([], _create_state(prev_filter_json,
                                                     entries_json,
                                                     self._backend))

                while True:
                    entries = await change_queue.get()

                    async with self._locks[conn]:
                        prev_filter = self._filters[conn]
                        prev_filter_json = conn.state.get('filter')
                        prev_entries_json = conn.state.get('entries')

                        previous_id = (prev_entries_json[0]['id']
                                       if prev_entries_json else 0)
                        entries = (entry for entry in entries
                                   if entry.id > previous_id)
                        entries = _filter_entries(prev_filter, entries)
                        entries_json = [encoder.entry_to_json(entry)
                                        for entry in entries]

                        if entries_json:
                            new_entries_json = itertools.chain(
                                entries_json, prev_entries_json)
                            new_entries_json = itertools.islice(
                                new_entries_json, prev_filter.max_results)
                            new_entries_json = list(new_entries_json)

                        else:
                            new_entries_json = prev_entries_json

                        conn.state.set([], _create_state(prev_filter_json,
                                                         new_entries_json,
                                                         self._backend))

        except Exception as e:
            mlog.error("connection error: %s", e, exc_info=e)

        finally:
            mlog.debug("closing connection")
            conn.close()
            self._locks.pop(conn)
            self._filters.pop(conn)

    async def _on_request(self, conn, name, data):
        if name != 'filter':
            raise Exception('invalid request name')

        new_filter = encoder.filter_from_json(data)
        new_filter = _sanitize_filter(new_filter)

        async with self._locks[conn]:
            prev_filter = self._filters[conn]
            if new_filter == prev_filter:
                return

            mlog.debug('setting new filter: %s', new_filter)
            new_filter_json = encoder.filter_to_json(new_filter)

            entries = await self._backend.query(new_filter)
            entries_json = [encoder.entry_to_json(entry) for entry in entries]

            self._filters[conn] = new_filter
            conn.state.set([], _create_state(new_filter_json,
                                             entries_json,
                                             self._backend))

    async def _backup_handler(self, request):
        response = aiohttp.web.StreamResponse()
        response.content_type = 'application/octet-stream'
        await response.prepare(request)

        max_results = 256
        last_id = None

        while True:
            entries = await self._backend.query(
                common.Filter(max_results=max_results,
                              last_id=last_id))
            if not entries:
                break

            for entry in entries:
                entry_json = encoder.entry_to_json(entry)
                entry_str = json.encode(entry_json)
                entry_bytes = entry_str.encode('utf-8')

                await response.write(entry_bytes + b'\n')

                last_id = entry.id - 1
                await asyncio.sleep(0)

        await response.write_eof()

        return response


def _create_state(filter_json, entries_json, backend):
    state = {'filter': filter_json,
             'entries': entries_json}

    if backend.first_id is not None:
        state['first_id'] = backend.first_id

    if backend.last_id is not None:
        state['last_id'] = backend.last_id

    return state


def _sanitize_filter(f):
    if f.max_results is None or f.max_results > max_results_limit:
        f = f._replace(max_results=max_results_limit)

    return f


def _filter_entries(f, entries):
    for i in entries:
        if f.last_id is not None and i.id > f.last_id:
            continue

        if (f.entry_timestamp_from is not None
                and i.timestamp < f.entry_timestamp_from):
            continue

        if (f.entry_timestamp_to is not None
                and i.timestamp > f.entry_timestamp_to):
            continue

        if f.facility is not None and i.msg.facility != f.facility:
            continue

        if f.severity is not None and i.msg.severity != f.severity:
            continue

        if not _match_str_filter(f.hostname, i.msg.hostname):
            continue

        if not _match_str_filter(f.app_name, i.msg.app_name):
            continue

        if not _match_str_filter(f.procid, i.msg.procid):
            continue

        if not _match_str_filter(f.msgid, i.msg.msgid):
            continue

        if not _match_str_filter(f.msg, i.msg.msg):
            continue

        yield i


def _match_str_filter(f, value):
    return not f or f in value
