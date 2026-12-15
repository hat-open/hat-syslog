import time

import pytest

from hat.syslog.server import common
from hat.syslog.server import encoder


base_filter = common.Filter(
    max_results=None,
    last_id=None,
    entry_timestamp_from=None,
    entry_timestamp_to=None,
    facility=None,
    severity=None,
    hostname=None,
    app_name=None,
    procid=None,
    msgid=None,
    msg=None)

filters = [
    base_filter,
    base_filter._replace(max_results=0,
                         last_id=0),
    base_filter._replace(max_results=10,
                         last_id=123456),
    base_filter._replace(entry_timestamp_from=round(time.time(), 3),
                         entry_timestamp_to=round(time.time(), 3)),
    base_filter._replace(facility=common.Facility.KERNEL,
                         severity=common.Severity.CRITICAL),
    base_filter._replace(hostname='host',
                         app_name='app1',
                         procid='1234',
                         msgid='msg.id',
                         msg='this is message'),
    base_filter._replace(hostname='',
                         msg='čćž')]

invalid_filter_jsons = [
    [],
    {'max_results': -1},
    {'max_results': True},
    {'last_id': 1.5},
    {'entry_timestamp_from': '2020-01-01'},
    {'facility': 'UNKNOWN'},
    {'hostname': 123}]

base_entry = common.Entry(
    id=1,
    timestamp=round(time.time(), 3),
    msg=common.Msg(
        facility=common.Facility.USER,
        severity=common.Severity.INFORMATIONAL,
        version=1,
        timestamp=None,
        hostname=None,
        app_name=None,
        procid=None,
        msgid=None,
        data=None,
        msg=None))

entries = [
    base_entry,
    base_entry._replace(id=0),
    base_entry._replace(id=123456),
    base_entry._replace(msg=base_entry.msg._replace(
        facility=common.Facility.LOCAL7,
        severity=common.Severity.DEBUG,
        timestamp=round(time.time(), 3),
        hostname='host',
        app_name='app',
        procid='1234',
        msgid='msgid',
        data={'x@1': {'a': 'b'}},
        msg='čćž'))]

valid_msg_json = {'facility': 'USER',
                  'severity': 'ERROR',
                  'version': 1}

invalid_entry_jsons = [
    [],
    {'id': 1,
     'timestamp': 1.0},
    {'id': -1,
     'timestamp': 1.0,
     'msg': valid_msg_json},
    {'id': True,
     'timestamp': 1.0,
     'msg': valid_msg_json},
    {'id': 1,
     'timestamp': '2020-01-01',
     'msg': valid_msg_json},
    {'id': 1,
     'timestamp': 1.0,
     'msg': {'facility': 'USER',
             'severity': 'ERROR'}}]


@pytest.mark.parametrize("filter", filters)
def test_filter_json_serialization(filter):
    filter_json = encoder.filter_to_json(filter)
    assert filter == encoder.filter_from_json(filter_json)


@pytest.mark.parametrize("entry", entries)
def test_entry_json_serialization(entry):
    entry_json = encoder.entry_to_json(entry)
    assert entry == encoder.entry_from_json(entry_json)


@pytest.mark.parametrize("filter_json", invalid_filter_jsons)
def test_invalid_filter_json_serialization(filter_json):
    with pytest.raises(Exception):
        encoder.filter_from_json(filter_json)


@pytest.mark.parametrize("entry_json", invalid_entry_jsons)
def test_invalid_entry_json_serialization(entry_json):
    with pytest.raises(Exception):
        encoder.entry_from_json(entry_json)


@pytest.mark.parametrize("filter, filter_json", [
    (base_filter,
     {}),
    (base_filter._replace(max_results=10,
                          facility=common.Facility.KERNEL,
                          severity=common.Severity.ERROR),
     {'max_results': 10,
      'facility': 'KERNEL',
      'severity': 'ERROR'}),
    (base_filter._replace(hostname='',
                          msg='abc'),
     {'hostname': '',
      'msg': 'abc'}),
])
def test_filter_to_json(filter, filter_json):
    assert encoder.filter_to_json(filter) == filter_json


@pytest.mark.parametrize("entry, entry_json", [
    (base_entry,
     {'id': 1,
      'timestamp': base_entry.timestamp,
      'msg': {'facility': 'USER',
              'severity': 'INFORMATIONAL',
              'version': 1}}),
    (base_entry._replace(msg=base_entry.msg._replace(
        hostname='host',
        data={'x@1': {'a': 'b'}},
        msg='abc')),
     {'id': 1,
      'timestamp': base_entry.timestamp,
      'msg': {'facility': 'USER',
              'severity': 'INFORMATIONAL',
              'version': 1,
              'hostname': 'host',
              'data': {'x@1': {'a': 'b'}},
              'msg': 'abc'}}),
])
def test_entry_to_json(entry, entry_json):
    assert encoder.entry_to_json(entry) == entry_json
