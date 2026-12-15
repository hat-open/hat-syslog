"""Data structures encoder/decoder"""

from hat.syslog.encoder import *  # NOQA

from hat import json

from hat.syslog.encoder import (msg_from_json,
                                msg_to_json)
from hat.syslog.server import common


def filter_to_json(filter: common.Filter) -> json.Data:
    """Convert filter to json data

    Attributes with ``None`` value are omitted.

    """
    filter_json = {key: value
                   for key, value in filter._asdict().items()
                   if value is not None}

    if filter.facility is not None:
        filter_json['facility'] = filter.facility.name

    if filter.severity is not None:
        filter_json['severity'] = filter.severity.name

    return filter_json


def filter_from_json(filter_json: json.Data) -> common.Filter:
    """Create filter from json data"""
    if not isinstance(filter_json, dict):
        raise ValueError('invalid filter')

    for key in ('max_results', 'last_id'):
        if key not in filter_json:
            continue

        value = filter_json[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f'invalid {key}')

    for key in ('entry_timestamp_from', 'entry_timestamp_to'):
        if key not in filter_json:
            continue

        value = filter_json[key]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(f'invalid {key}')

    facility = (common.Facility[filter_json['facility']]
                if 'facility' in filter_json else None)

    severity = (common.Severity[filter_json['severity']]
                if 'severity' in filter_json else None)

    for key in ('hostname', 'app_name', 'procid', 'msgid', 'msg'):
        if key not in filter_json:
            continue

        if not isinstance(filter_json[key], str):
            raise ValueError(f'invalid {key}')

    return common.Filter(
        max_results=filter_json.get('max_results'),
        last_id=filter_json.get('last_id'),
        entry_timestamp_from=filter_json.get('entry_timestamp_from'),
        entry_timestamp_to=filter_json.get('entry_timestamp_to'),
        facility=facility,
        severity=severity,
        hostname=filter_json.get('hostname'),
        app_name=filter_json.get('app_name'),
        procid=filter_json.get('procid'),
        msgid=filter_json.get('msgid'),
        msg=filter_json.get('msg'))


def entry_to_json(entry: common.Entry) -> json.Data:
    """Convert entry to json data"""
    return {**entry._asdict(),
            'msg': msg_to_json(entry.msg)}


def entry_from_json(entry_json: json.Data) -> common.Entry:
    """Create entry from json data"""
    if not isinstance(entry_json, dict):
        raise ValueError('invalid entry')

    entry_id = entry_json['id']
    if (not isinstance(entry_id, int) or isinstance(entry_id, bool) or
            entry_id < 0):
        raise ValueError('invalid id')

    timestamp = entry_json['timestamp']
    if not isinstance(timestamp, (int, float)) or isinstance(timestamp, bool):
        raise ValueError('invalid timestamp')

    return common.Entry(
        id=entry_id,
        timestamp=timestamp,
        msg=msg_from_json(entry_json['msg']))
