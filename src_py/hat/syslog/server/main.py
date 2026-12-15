"""Syslog Server main module"""

from pathlib import Path
import argparse
import asyncio
import contextlib
import logging.config
import sys
import time

import appdirs

from hat import aio
from hat import json

from hat.syslog.server import common
from hat.syslog.server.backend import create_backend
from hat.syslog.server.syslog import create_syslog_server
from hat.syslog.server.ui import create_web_server


mlog: logging.Logger = logging.getLogger('hat.syslog.server.main')
"""Module logger"""

user_data_dir: Path = Path(appdirs.user_data_dir('hat'))
"""User data directory path"""

default_log_level: str = 'INFO'
"""Default console log level"""

default_ui_addr: str = 'http://0.0.0.0:23020'
"""Default UI listening address"""

default_db_path: Path = user_data_dir / 'syslog.db'
"""Default DB file path"""

default_db_low_size: int = 1_000_000
"""Default DB low size count"""

default_db_high_size: int = 10_000_000
"""Default DB high size count"""

default_syslog_addrs: list[str] = ['tcp://0.0.0.0:6514',
                                   'udp://0.0.0.0:6514']
"""Default syslog listening addresses"""

default_syslog_max_msg_size: int = 64 * 1024
"""Default syslog max message size"""


def create_argument_parser() -> argparse.ArgumentParser:
    """Create argument parser"""
    parser = argparse.ArgumentParser(
        description="Syslog Server listening for syslog messages. "
                    "If listening addresses are not provided, Syslog Server "
                    "listens on 'tcp://0.0.0.0:6514' and "
                    "'udp://0.0.0.0:6514'.")
    parser.add_argument(
        '--log-level', metavar='LEVEL', default=default_log_level,
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        help=f"console log level (default {default_log_level})")
    parser.add_argument(
        '--log-access', action='store_true',
        help="include access logs in console log")
    parser.add_argument(
        '--log-conf', metavar='PATH', type=Path, default=None,
        help="path to json/yaml/toml custom log configuration as specified by "
             "https://docs.python.org/3/library/logging.config.html#configuration-dictionary-schema")  # NOQA
    parser.add_argument(
        '--ui-addr', metavar='ADDR', default=default_ui_addr,
        help=f"UI listening address (default {default_ui_addr})")
    parser.add_argument(
        '--db-path', metavar='PATH', type=Path, default=default_db_path,
        help="sqlite database file path "
             "(default $XDG_DATA_HOME/hat/syslog.db)")
    parser.add_argument(
        '--db-low-size', metavar='N', type=int, default=default_db_low_size,
        help=f"number of messages kept in database after database "
             f"cleanup (default {default_db_low_size})")
    parser.add_argument(
        '--db-high-size', metavar='N', type=int, default=default_db_high_size,
        help=f"number of messages that will trigger database cleanup "
             f"(0 disables cleanup, default {default_db_high_size})")
    parser.add_argument(
        '--db-enable-archive', action='store_true',
        help="should messages, deleted during database cleanup, be kept "
             "in archive files")
    parser.add_argument(
        '--syslog-cert-path', metavar='PATH', type=Path, default=None,
        help="certificate PEM path used in case of tls syslog (can also "
             "contain private key)")
    parser.add_argument(
        '--syslog-key-path', metavar='PATH', type=Path, default=None,
        help="private key PEM path used in case of tls syslog")
    parser.add_argument(
        '--syslog-max-msg-size', metavar='N', type=int,
        default=default_syslog_max_msg_size,
        help=f"maximum syslog message size in bytes "
             f"(default {default_syslog_max_msg_size})")
    parser.add_argument(
        'syslog_addrs', metavar='ADDR', nargs='*',
        default=default_syslog_addrs,
        help="syslog listening address (supported addresses: "
             "'tcp://<host>:<port>', 'udp://<host>:<port>', 'unix:<path>', "
             "'unixgram:<path>', 'tcp+tls://<host>:<port>' and "
             "'unix+tls:<path>')")
    return parser


def get_logging_conf(log_level: str,
                     log_access: bool,
                     log_conf_path: Path | None
                     ) -> json.Data:
    """Get logging configuration"""
    if log_conf_path:
        conf = json.decode_file(log_conf_path)

        validator = json.DefaultSchemaValidator(json.json_schema_repo)
        validator.validate('hat-json://logging.yaml', conf)

        return conf

    return {
        'version': 1,
        'formatters': {
            'console_formatter': {
                'format': '[%(asctime)s %(levelname)s %(name)s] %(message)s'}},
        'handlers': {
            'console_handler': {
                'class': 'logging.StreamHandler',
                'formatter': 'console_formatter',
                'level': log_level}},
        'root': {
            'level': log_level,
            'handlers': ['console_handler']},
        'loggers': {
            'aiohttp.access': {
                'propagate': log_access}},
        'disable_existing_loggers': False}


def main():
    """Syslog Server"""
    parser = create_argument_parser()
    args = parser.parse_args()

    if args.db_low_size < 0:
        parser.error("--db-low-size can not be negative")

    if args.db_high_size < 0:
        parser.error("--db-high-size can not be negative")

    if args.db_high_size > 0 and args.db_low_size > args.db_high_size:
        parser.error("--db-low-size can not be greater than --db-high-size")

    syslog_addrs = []
    for syslog_addr in args.syslog_addrs:
        try:
            syslog_addrs.append(common.parse_address(syslog_addr))

        except ValueError as e:
            parser.error(f"invalid syslog address '{syslog_addr}': {e}")

    if args.syslog_cert_path is None and any(i.tls for i in syslog_addrs):
        parser.error("tls syslog address requires --syslog-cert-path")

    if args.syslog_cert_path is None and args.syslog_key_path is not None:
        parser.error("--syslog-key-path requires --syslog-cert-path")

    if args.syslog_max_msg_size < 1:
        parser.error("--syslog-max-msg-size must be positive")

    logging_conf = get_logging_conf(log_level=args.log_level,
                                    log_access=args.log_access,
                                    log_conf_path=args.log_conf)
    logging.config.dictConfig(logging_conf)

    with contextlib.suppress(asyncio.CancelledError):
        aio.run_asyncio(async_main(
            ui_addr=args.ui_addr,
            db_path=args.db_path,
            db_low_size=args.db_low_size,
            db_high_size=args.db_high_size,
            db_enable_archive=args.db_enable_archive,
            syslog_cert_path=args.syslog_cert_path,
            syslog_key_path=args.syslog_key_path,
            syslog_max_msg_size=args.syslog_max_msg_size,
            syslog_addrs=syslog_addrs))


async def async_main(ui_addr: str,
                     db_path: Path,
                     db_low_size: int,
                     db_high_size: int,
                     db_enable_archive: bool,
                     syslog_cert_path: Path | None,
                     syslog_key_path: Path | None,
                     syslog_max_msg_size: int,
                     syslog_addrs: list[common.Address]):
    """Syslog Server async main"""
    backend = None
    web_server = None
    syslog_servers = []

    def on_entries(entries):
        if web_server:
            web_server.notify_entries(entries)

    def on_delete():
        if web_server:
            web_server.notify_delete()

    async def on_msg(msg):
        await backend.register(time.time(), msg)

    async def on_close():
        for syslog_server in syslog_servers:
            await syslog_server.async_close()

        if web_server:
            await web_server.async_close()

        if backend:
            await backend.async_close()

    async_group = aio.Group()
    async_group.spawn(aio.call_on_cancel, on_close)

    try:
        mlog.debug("creating backend...")
        backend = await create_backend(path=db_path,
                                       low_size=db_low_size,
                                       high_size=db_high_size,
                                       enable_archive=db_enable_archive,
                                       entries_cb=on_entries,
                                       delete_cb=on_delete)
        await _bind_resource(async_group, backend)

        mlog.debug("creating web server...")
        web_server = await create_web_server(addr=ui_addr,
                                             backend=backend)
        await _bind_resource(async_group, web_server)

        mlog.debug("creating syslog servers...")
        for syslog_addr in syslog_addrs:
            syslog_server = await create_syslog_server(
                addr=syslog_addr,
                msg_cb=on_msg,
                cert_path=syslog_cert_path,
                key_path=syslog_key_path,
                max_msg_size=syslog_max_msg_size)
            await _bind_resource(async_group, syslog_server)

            syslog_servers.append(syslog_server)

        mlog.debug("initialization done")
        await async_group.wait_closing()

    finally:
        mlog.debug("closing...")
        await aio.uncancellable(async_group.async_close())


async def _bind_resource(async_group: aio.Group, resource: aio.Resource):
    try:
        async_group.spawn(aio.call_on_done, resource.wait_closing(),
                          async_group.close)

    except BaseException:
        await aio.uncancellable(resource.async_close())
        raise


if __name__ == '__main__':
    sys.argv[0] = 'hat-syslog-server'
    sys.exit(main())
