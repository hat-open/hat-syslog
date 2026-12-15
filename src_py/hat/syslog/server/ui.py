"""Web server implementation"""

import contextlib
import importlib.resources
import logging
import string
import typing
import urllib.parse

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


async def create_web_server(addr: str,
                            backend: hat.syslog.server.backend.Backend,
                            *,
                            max_results_limit: int = 200,
                            autoflush_delay: float = 0.2
                            ) -> 'WebServer':
    """Create web server"""
    srv = WebServer()
    srv._backend = backend
    srv._max_results_limit = max_results_limit
    srv._conns = {}

    exit_stack = contextlib.ExitStack()
    try:
        ui_path = exit_stack.enter_context(
            importlib.resources.as_file(
                importlib.resources.files(__package__) / 'ui'))

        url = urllib.parse.urlparse(addr)
        srv._srv = await juggler.listen(
            addr=net.TcpAddress(url.hostname, url.port),
            connection_cb=srv._on_connection,
            request_cb=srv._on_request,
            static_dir=ui_path,
            autoflush_delay=autoflush_delay,
            additional_routes=[aiohttp.web.get('/backup',
                                               srv._backup_handler)])

    except BaseException:
        exit_stack.close()
        raise

    srv.async_group.spawn(aio.call_on_cancel, exit_stack.close)

    mlog.debug("web server listening on %s", addr)
    return srv


class WebServer(aio.Resource):

    @property
    def async_group(self) -> aio.Group:
        """Async group"""
        return self._srv.async_group

    def notify_entries(self, entries: list[common.Entry]):
        event = _EntriesEvent(entries=entries)

        for connection in self._conns.values():
            connection.notify_event(event)

    def notify_delete(self):
        event = _DeleteEvent()

        for connection in self._conns.values():
            connection.notify_event(event)

    def _on_connection(self, conn: juggler.Connection):
        mlog.debug("new connection")

        connection = _Connection(conn=conn,
                                 backend=self._backend,
                                 max_results_limit=self._max_results_limit)

        connection.async_group.spawn(aio.call_on_cancel, self._conns.pop, conn)
        self._conns[conn] = connection

    def _on_request(self,
                    conn: juggler.Connection,
                    name: str,
                    data: json.Data):
        if name != 'filter':
            raise Exception('invalid request name')

        flt = encoder.filter_from_json(data)
        if (flt.max_results is None or
                flt.max_results > self._max_results_limit):
            flt = flt._replace(max_results=self._max_results_limit)

        self._conns[conn].notify_event(_FilterEvent(filter=flt))

    async def _backup_handler(self,
                              request: aiohttp.web.Request
                              ) -> aiohttp.web.StreamResponse:
        response = aiohttp.web.StreamResponse()
        response.content_type = 'application/octet-stream'
        await response.prepare(request)

        flt = common.Filter(max_results=256)

        while True:
            entries = await self._backend.query(flt)
            if not entries:
                break

            data = ''.join(json.encode(encoder.entry_to_json(entry)) + '\n'
                           for entry in entries)
            await response.write(data.encode('utf-8'))

            flt = flt._replace(last_id=entries[-1].id - 1)

        await response.write_eof()

        return response


class _FilterEvent(typing.NamedTuple):
    filter: common.Filter


class _EntriesEvent(typing.NamedTuple):
    entries: list[common.Entry]


class _DeleteEvent(typing.NamedTuple):
    pass


_Event: typing.TypeAlias = _FilterEvent | _EntriesEvent | _DeleteEvent


class _Connection(aio.Resource):

    def __init__(self,
                 conn: juggler.Connection,
                 backend: hat.syslog.server.backend.Backend,
                 max_results_limit: int):
        self._conn = conn
        self._backend = backend
        self._filter = common.Filter(max_results=max_results_limit)
        self._event_queue = aio.Queue()

        self._event_queue.put_nowait(_FilterEvent(filter=self._filter))

        self.async_group.spawn(self._event_loop)

    @property
    def async_group(self) -> aio.Group:
        return self._conn.async_group

    def notify_event(self, event: _Event):
        self._event_queue.put_nowait(event)

    async def _event_loop(self):
        try:
            while True:
                event = await self._event_queue.get()
                await self._process_event(event)

        except Exception as e:
            mlog.error("connection error: %s", e, exc_info=e)

        finally:
            mlog.debug("closing connection")
            self.close()

    async def _process_event(self, event: _Event):
        if isinstance(event, (_FilterEvent, _DeleteEvent)):
            if isinstance(event, _FilterEvent):
                mlog.debug('setting new filter: %s', event.filter)
                self._filter = event.filter

            entries = await self._backend.query(self._filter)
            entries_json = [encoder.entry_to_json(entry) for entry in entries]

        elif isinstance(event, _EntriesEvent):
            prev_entries_json = self._conn.state.get('entries')
            last_entry_id = (prev_entries_json[0]['id']
                             if prev_entries_json else 0)
            new_entries_json = [encoder.entry_to_json(entry)
                                for entry in event.entries
                                if entry.id > last_entry_id and
                                _match_filter(self._filter, entry)]
            entries_json = (new_entries_json +
                            prev_entries_json)[:self._filter.max_results]

        else:
            raise TypeError('unsupported event type')

        state = {'filter': encoder.filter_to_json(self._filter),
                 'entries': entries_json}

        if self._backend.first_id is not None:
            state['first_id'] = self._backend.first_id

        if self._backend.last_id is not None:
            state['last_id'] = self._backend.last_id

        self._conn.state.set([], state)


def _match_filter(flt: common.Filter, entry: common.Entry) -> bool:
    if flt.last_id is not None and entry.id > flt.last_id:
        return False

    if (flt.entry_timestamp_from is not None and
            entry.timestamp < flt.entry_timestamp_from):
        return False

    if (flt.entry_timestamp_to is not None and
            entry.timestamp > flt.entry_timestamp_to):
        return False

    if flt.facility is not None and entry.msg.facility != flt.facility:
        return False

    if flt.severity is not None and entry.msg.severity != flt.severity:
        return False

    return (_match_str_filter(flt.hostname, entry.msg.hostname) and
            _match_str_filter(flt.app_name, entry.msg.app_name) and
            _match_str_filter(flt.procid, entry.msg.procid) and
            _match_str_filter(flt.msgid, entry.msg.msgid) and
            _match_str_filter(flt.msg, entry.msg.msg))


def _match_str_filter(value_filter: str | None, value: str | None) -> bool:
    if value_filter is None:
        return True

    if value is None:
        return False

    return (value_filter.translate(_ascii_lower_table) in
            value.translate(_ascii_lower_table))


_ascii_lower_table = str.maketrans(string.ascii_uppercase,
                                   string.ascii_lowercase)
