import datetime
import time

import pytest

from hat.syslog import common
from hat.syslog import encoder


base_msg = common.Msg(
    facility=common.Facility.USER,
    severity=common.Severity.INFORMATIONAL,
    version=1,
    timestamp=None,
    hostname=None,
    app_name=None,
    procid=None,
    msgid=None,
    data=None,
    msg=None)

valid_msgs = [
    base_msg,
    base_msg._replace(facility=common.Facility.KERNEL,
                      severity=common.Severity.EMERGENCY),
    base_msg._replace(facility=common.Facility.LOCAL7,
                      severity=common.Severity.DEBUG,
                      version=999),
    base_msg._replace(timestamp=round(time.time(), 3),
                      hostname='abc1',
                      app_name='abc2',
                      procid='abc3',
                      msgid='abc4',
                      data={'xyz@1': {'a': 'b',
                                      'd': 'e',
                                      'f': '"]\\\\',
                                      'g': ''},
                            'abc@1': {}},
                      msg='abcabcabcabc'),
    base_msg._replace(hostname='h' * 255,
                      app_name='a' * 48,
                      procid='p' * 128,
                      msgid='m' * 32),
    base_msg._replace(data={'x@1': {'a': 'čćž'}}),
    base_msg._replace(msg='[not data] first line\nsecond line čćž')]

invalid_msgs = [
    base_msg._replace(facility=None,
                      severity=None,
                      version=None),
    base_msg._replace(version=0),
    base_msg._replace(version=1000),
    base_msg._replace(hostname='h' * 256),
    base_msg._replace(hostname='host name'),
    base_msg._replace(app_name='app-č'),
    base_msg._replace(msgid='m' * 33),
    base_msg._replace(data={'x y': {}}),
    base_msg._replace(data={'x@1': {'a=b': 'c'}})]

invalid_msg_jsons = [
    {'facility': 'USER',
     'severity': 'ERROR'},
    {'facility': 'UNKNOWN',
     'severity': 'ERROR',
     'version': 1},
    {'facility': 'USER',
     'severity': 'ERROR',
     'version': '1'},
    {'facility': 'USER',
     'severity': 'ERROR',
     'version': 1,
     'timestamp': '2020-01-01'},
    {'facility': 'USER',
     'severity': 'ERROR',
     'version': 1,
     'hostname': 123},
    {'facility': 'USER',
     'severity': 'ERROR',
     'version': 1,
     'data': {'x@1': {'a': 1}}}]


@pytest.mark.parametrize("msg_str, msg", [
    ("<34>1 2003-10-11T22:14:15.003Z mymachine.example.com su - ID47 - "
     "\ufeff'su root' failed for lonvick on /dev/pts/8",
     base_msg._replace(
         facility=common.Facility.AUTHORIZATION1,
         severity=common.Severity.CRITICAL,
         timestamp=datetime.datetime(
             2003, 10, 11, 22, 14, 15, 3000,
             tzinfo=datetime.timezone.utc).timestamp(),
         hostname='mymachine.example.com',
         app_name='su',
         msgid='ID47',
         msg="'su root' failed for lonvick on /dev/pts/8")),
    ("<165>1 2003-08-24T05:14:15.000003-07:00 192.0.2.1 myproc 8710 - - "
     "%% It's time to make the do-nuts.",
     base_msg._replace(
         facility=common.Facility.LOCAL4,
         severity=common.Severity.NOTICE,
         timestamp=datetime.datetime(
             2003, 8, 24, 5, 14, 15, 3,
             tzinfo=datetime.timezone(datetime.timedelta(hours=-7))
         ).timestamp(),
         hostname='192.0.2.1',
         app_name='myproc',
         procid='8710',
         msg="%% It's time to make the do-nuts.")),
    ('<165>1 2003-10-11T22:14:15.003Z mymachine.example.com evntslog - ID47 '
     '[exampleSDID@32473 iut="3" eventSource="Application" eventID="1011"] '
     '\ufeffAn application event log entry...',
     base_msg._replace(
         facility=common.Facility.LOCAL4,
         severity=common.Severity.NOTICE,
         timestamp=datetime.datetime(
             2003, 10, 11, 22, 14, 15, 3000,
             tzinfo=datetime.timezone.utc).timestamp(),
         hostname='mymachine.example.com',
         app_name='evntslog',
         msgid='ID47',
         data={'exampleSDID@32473': {'iut': '3',
                                     'eventSource': 'Application',
                                     'eventID': '1011'}},
         msg='An application event log entry...')),
    ('<165>1 2003-10-11T22:14:15.003Z mymachine.example.com evntslog - ID47 '
     '[exampleSDID@32473 iut="3" eventSource="Application" eventID="1011"]'
     '[examplePriority@32473 class="high"]',
     base_msg._replace(
         facility=common.Facility.LOCAL4,
         severity=common.Severity.NOTICE,
         timestamp=datetime.datetime(
             2003, 10, 11, 22, 14, 15, 3000,
             tzinfo=datetime.timezone.utc).timestamp(),
         hostname='mymachine.example.com',
         app_name='evntslog',
         msgid='ID47',
         data={'exampleSDID@32473': {'iut': '3',
                                     'eventSource': 'Application',
                                     'eventID': '1011'},
               'examplePriority@32473': {'class': 'high'}})),
    ('<14>1 2003-10-11T22:14:15Z - - - - -',
     base_msg._replace(timestamp=datetime.datetime(
         2003, 10, 11, 22, 14, 15,
         tzinfo=datetime.timezone.utc).timestamp())),
    ('<14>1 2003-10-11T22:14:15.123456789Z - - - - -',
     base_msg._replace(timestamp=datetime.datetime(
         2003, 10, 11, 22, 14, 15, 123456,
         tzinfo=datetime.timezone.utc).timestamp())),
    ('<14>1 - - - - - [x@1 a="\\n\\"\\]\\\\"]',
     base_msg._replace(data={'x@1': {'a': '\\n"]\\'}})),
])
def test_msg_from_str(msg_str, msg):
    assert encoder.msg_from_str(msg_str) == msg


@pytest.mark.parametrize("msg_str", [
    '',
    '<14>1 - - - - -',
    '14>1 - - - - - -',
    '<14> - - - - - -',
    '<14>01 - - - - - -',
    '<192>1 - - - - - -',
    '<14>1 - - - - č -',
    '<14>1 - host\tname - - - -',
    '<14>1 2003-10-11T22:14:15 - - - - -',
    '<14>1 2003-13-11T22:14:15Z - - - - -',
    '<14>1 -  - - - -',
    f'<14>1 - {"h" * 256} - - - -',
    f'<14>1 - - {"a" * 49} - - -',
    f'<14>1 - - - {"p" * 129} - -',
    f'<14>1 - - - - {"m" * 33} -',
    '<14>1 - - - - - x',
    '<14>1 - - - - - []',
    '<14>1 - - - - - [x@1][x@1]',
    '<14>1 - - - - - [x@1 a=b]',
    '<14>1 - - - - - [x@1 a="b"',
    '<14>1 - - - - - -msg',
    '<14>1 - - - - - [x@1]msg',
])
def test_invalid_msg_from_str(msg_str):
    with pytest.raises(ValueError):
        encoder.msg_from_str(msg_str)


@pytest.mark.parametrize("msg, msg_str", [
    (base_msg,
     '<14>1 - - - - - -'),
    (base_msg._replace(facility=common.Facility.KERNEL,
                       severity=common.Severity.EMERGENCY),
     '<0>1 - - - - - -'),
    (base_msg._replace(facility=common.Facility.LOCAL7,
                       severity=common.Severity.DEBUG,
                       version=999),
     '<191>999 - - - - - -'),
    (base_msg._replace(timestamp=datetime.datetime(
                           2003, 10, 11, 22, 14, 15, 3000,
                           tzinfo=datetime.timezone.utc).timestamp(),
                       hostname='mymachine.example.com',
                       app_name='su',
                       procid='1234',
                       msgid='ID47'),
     '<14>1 2003-10-11T22:14:15.003000Z mymachine.example.com su 1234 ID47 -'),
    (base_msg._replace(data={'x@1': {'a': 'b',
                                     'c': '"]\\'},
                             'y@1': {}}),
     '<14>1 - - - - - [x@1 a="b" c="\\"\\]\\\\"][y@1]'),
    (base_msg._replace(msg='abc'),
     '<14>1 - - - - - - \ufeffabc'),
    (base_msg._replace(data={'x@1': {}},
                       msg='abc'),
     '<14>1 - - - - - [x@1] \ufeffabc'),
])
def test_msg_to_str(msg, msg_str):
    assert encoder.msg_to_str(msg) == msg_str


@pytest.mark.parametrize("msg", valid_msgs)
def test_valid_msg_str_serialization(msg):
    msg_str = encoder.msg_to_str(msg)
    assert msg == encoder.msg_from_str(msg_str)


@pytest.mark.parametrize("msg", valid_msgs)
def test_valid_msg_json_serialization(msg):
    msg_json = encoder.msg_to_json(msg)
    assert msg == encoder.msg_from_json(msg_json)


@pytest.mark.parametrize("msg", invalid_msgs)
def test_invalid_msg_str_serialization(msg):
    with pytest.raises(Exception):
        encoder.msg_to_str(msg)


@pytest.mark.parametrize("msg_json", invalid_msg_jsons)
def test_invalid_msg_json_serialization(msg_json):
    with pytest.raises(Exception):
        encoder.msg_from_json(msg_json)
