"""Common syslog data structures"""

import enum
import typing
import urllib.parse

from hat.drivers import net


Timestamp: typing.TypeAlias = float

Data: typing.TypeAlias = dict[str, dict[str, str]]


class Address(typing.NamedTuple):
    addr: net.TcpAddress | net.UdpAddress | net.UnixAddress
    stream: bool
    tls: bool


class Facility(enum.Enum):
    KERNEL = 0
    USER = 1
    MAIL = 2
    SYSTEM = 3
    AUTHORIZATION1 = 4
    INTERNAL = 5
    PRINTER = 6
    NETWORK = 7
    UUCP = 8
    CLOCK1 = 9
    AUTHORIZATION2 = 10
    FTP = 11
    NTP = 12
    AUDIT = 13
    ALERT = 14
    CLOCK2 = 15
    LOCAL0 = 16
    LOCAL1 = 17
    LOCAL2 = 18
    LOCAL3 = 19
    LOCAL4 = 20
    LOCAL5 = 21
    LOCAL6 = 22
    LOCAL7 = 23


class Severity(enum.Enum):
    EMERGENCY = 0
    ALERT = 1
    CRITICAL = 2
    ERROR = 3
    WARNING = 4
    NOTICE = 5
    INFORMATIONAL = 6
    DEBUG = 7


class Msg(typing.NamedTuple):
    facility: Facility
    severity: Severity
    version: int
    timestamp: Timestamp | None
    hostname: str | None
    app_name: str | None
    procid: str | None
    msgid: str | None
    data: Data | None
    msg: str | None


def parse_address(url: str) -> Address:
    """Parse syslog address URL"""
    parsed = urllib.parse.urlsplit(url)

    if parsed.query or parsed.fragment:
        raise ValueError('address query and fragment are not supported')

    if parsed.scheme == 'tcp':
        return Address(addr=net.TcpAddress(*_get_host_port(parsed)),
                       stream=True,
                       tls=False)

    if parsed.scheme == 'tcp+tls':
        return Address(addr=net.TcpAddress(*_get_host_port(parsed)),
                       stream=True,
                       tls=True)

    if parsed.scheme == 'udp':
        return Address(addr=net.UdpAddress(*_get_host_port(parsed)),
                       stream=False,
                       tls=False)

    if parsed.scheme == 'unix':
        return Address(addr=net.UnixAddress(_get_unix_path(parsed)),
                       stream=True,
                       tls=False)

    if parsed.scheme == 'unix+tls':
        return Address(addr=net.UnixAddress(_get_unix_path(parsed)),
                       stream=True,
                       tls=True)

    if parsed.scheme == 'unixgram':
        return Address(addr=net.UnixAddress(_get_unix_path(parsed)),
                       stream=False,
                       tls=False)

    raise ValueError('unsupported address scheme')


def _get_host_port(parsed: urllib.parse.SplitResult) -> tuple[str, int]:
    if parsed.path not in ('', '/'):
        raise ValueError('address path is not supported')

    host = parsed.hostname
    if not host:
        raise ValueError('missing host')

    port = parsed.port
    if port is None:
        raise ValueError('missing port')

    return host, port


def _get_unix_path(parsed: urllib.parse.SplitResult) -> str:
    if parsed.netloc:
        raise ValueError('invalid absolute path')

    if not parsed.path:
        raise ValueError('missing unix socket path')

    return urllib.parse.unquote(parsed.path)
