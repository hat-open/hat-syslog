"""Syslog test message generator"""

import argparse
import asyncio
import contextlib
import logging.config
import math
import sys

from hat import aio

from hat.syslog import common


mlog: logging.Logger = logging.getLogger('hat.syslog.generator')
"""Module logger"""


def create_argument_parser() -> argparse.ArgumentParser:
    """Create argument parser"""

    def addr_type(value: str) -> str:
        try:
            common.parse_address(value)

        except ValueError as e:
            raise argparse.ArgumentTypeError(
                f"invalid address '{value}' ({e})")

        return value

    def number_type(number_cls: type[int] | type[float],
                    min_value: int | float,
                    min_inclusive: bool = True):

        def parse(value: str) -> int | float:
            try:
                number = number_cls(value)
                if not math.isfinite(number):
                    raise ValueError()

            except ValueError:
                raise argparse.ArgumentTypeError(
                    f"invalid {number_cls.__name__} value '{value}'")

            if number < min_value or (number == min_value and
                                      not min_inclusive):
                op = '>=' if min_inclusive else '>'
                raise argparse.ArgumentTypeError(
                    f"invalid value '{value}' (should be {op} {min_value})")

            return number

        return parse

    parser = argparse.ArgumentParser(
        description=("Supported ADDR formats are 'tcp://<host>:<port>', "
                     "'udp://<host>:<port>', 'unix:<path>', "
                     "'unixgram:<path>', 'tcp+tls://<host>:<port>' and "
                     "'unix+tls:<path>'."))
    parser.add_argument(
        '--addr', metavar='ADDR', type=addr_type,
        default='tcp://127.0.0.1:6514',
        help="syslog server address (default tcp://127.0.0.1:6514)")
    parser.add_argument(
        '--count', metavar='N', type=number_type(int, 0), default=1,
        help="number of log messages (default 1)")
    parser.add_argument(
        '--text', metavar='TEXT', default='syslog generator test',
        help="log message text")
    parser.add_argument(
        '--level', metavar='LEVEL', default='INFO',
        choices=('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'),
        help="log level")
    parser.add_argument(
        '--with-exc', action='store_true',
        help="include exception")
    parser.add_argument(
        '--queue-size', metavar='N', type=number_type(int, 1), default=1024,
        help="client's log message queue size (default 1024)")
    parser.add_argument(
        '--socket-timeout', metavar='T',
        type=number_type(float, 0, min_inclusive=False), default=5,
        help="client's socket timeout in seconds (default 5)")
    parser.add_argument(
        '--close-timeout', metavar='T', type=number_type(float, 0), default=1,
        help="client's close timeout in seconds (default 1)")
    parser.add_argument(
        '--msg-delay', metavar='T', type=number_type(float, 0), default=0.01,
        help="time delay between message generation in seconds "
             "(default 0.01)")
    return parser


def main():
    """Syslog test message generator"""
    parser = create_argument_parser()
    args = parser.parse_args()

    logging.config.dictConfig({
        'version': 1,
        'handlers': {
            'syslog': {
                'class': 'hat.syslog.handler.SyslogHandler',
                'addr': args.addr,
                'level': args.level,
                'queue_size': args.queue_size,
                'socket_timeout': args.socket_timeout,
                'close_timeout': args.close_timeout}},
        'loggers': {
            'asyncio': {
                'level': 'INFO'}},
        'root': {
            'level': args.level,
            'handlers': ['syslog']},
        'disable_existing_loggers': False})

    with contextlib.suppress(asyncio.CancelledError):
        aio.run_asyncio(async_main(count=args.count,
                                   text=args.text,
                                   level=getattr(logging, args.level),
                                   with_exc=args.with_exc,
                                   msg_delay=args.msg_delay))


async def async_main(count: int,
                     text: str,
                     level: int,
                     with_exc: bool,
                     msg_delay: float):
    """Async main"""
    msg_format = f'{{}} {{:0{len(str(count))}}}'

    for i in range(count):
        if i > 0:
            await asyncio.sleep(msg_delay)

        msg = msg_format.format(text, i)
        exc_info = _create_exception(msg) if with_exc else None
        mlog.log(level, msg, exc_info=exc_info)


def _create_exception(msg: str) -> Exception:
    try:
        raise Exception(msg)

    except Exception as e:
        return e


if __name__ == '__main__':
    sys.argv[0] = 'hat-syslog-generator'
    sys.exit(main())
