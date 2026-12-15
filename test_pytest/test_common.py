import pytest

from hat.drivers import net

from hat.syslog import common


@pytest.mark.parametrize("url, addr", [
    ('tcp://127.0.0.1:6514',
     common.Address(addr=net.TcpAddress(host='127.0.0.1', port=6514),
                    stream=True,
                    tls=False)),
    ('tcp://localhost:6514/',
     common.Address(addr=net.TcpAddress(host='localhost', port=6514),
                    stream=True,
                    tls=False)),
    ('tcp://[::1]:6514',
     common.Address(addr=net.TcpAddress(host='::1', port=6514),
                    stream=True,
                    tls=False)),
    ('TCP://127.0.0.1:6514',
     common.Address(addr=net.TcpAddress(host='127.0.0.1', port=6514),
                    stream=True,
                    tls=False)),
    ('tcp+tls://127.0.0.1:6514',
     common.Address(addr=net.TcpAddress(host='127.0.0.1', port=6514),
                    stream=True,
                    tls=True)),
    ('udp://127.0.0.1:514',
     common.Address(addr=net.UdpAddress(host='127.0.0.1', port=514),
                    stream=False,
                    tls=False)),
    ('udp://[::1]:514',
     common.Address(addr=net.UdpAddress(host='::1', port=514),
                    stream=False,
                    tls=False)),
    ('unix:/run/syslog.sock',
     common.Address(addr=net.UnixAddress('/run/syslog.sock'),
                    stream=True,
                    tls=False)),
    ('unix:///run/syslog.sock',
     common.Address(addr=net.UnixAddress('/run/syslog.sock'),
                    stream=True,
                    tls=False)),
    ('unix:syslog.sock',
     common.Address(addr=net.UnixAddress('syslog.sock'),
                    stream=True,
                    tls=False)),
    ('unix:/tmp/a%20b%23c.sock',
     common.Address(addr=net.UnixAddress('/tmp/a b#c.sock'),
                    stream=True,
                    tls=False)),
    ('unix+tls:/run/syslog.sock',
     common.Address(addr=net.UnixAddress('/run/syslog.sock'),
                    stream=True,
                    tls=True)),
    ('unixgram:/dev/log',
     common.Address(addr=net.UnixAddress('/dev/log'),
                    stream=False,
                    tls=False)),
])
def test_parse_address(url, addr):
    assert common.parse_address(url) == addr


@pytest.mark.parametrize("url", [
    '',
    '127.0.0.1:6514',
    'tls://127.0.0.1:6514',
    'udp+tls://127.0.0.1:514',
    'tcp://127.0.0.1',
    'tcp://:6514',
    'tcp://127.0.0.1:6514/path',
    'tcp://127.0.0.1:6514?a=b',
    'tcp://127.0.0.1:6514#a',
    'tcp://127.0.0.1:65536',
    'unix:',
    'unix://host/run/syslog.sock',
])
def test_parse_address_invalid(url):
    with pytest.raises(ValueError):
        common.parse_address(url)
