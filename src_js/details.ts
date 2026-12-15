import * as u from '@hat-open/util';
import r from '@hat-open/renderer';

import * as common from './common.js';


export function detailsVt(): u.VNodeChild {
    const state = common.getState();
    const entries = state.local.selectedEntries;
    const width = state.local.details.width;

    if (entries.length < 1)
        return [];

    return [
        ['div.details-resizer', {
            on: {
                mousedown: u.draggerMouseDownHandler(evt => {
                    const el = (evt.target as HTMLElement).nextElementSibling;
                    if (!el)
                        return null;

                    const width = el.clientWidth;
                    return (_, dx) => {
                        r.set(['local', 'details', 'width'], width - dx);
                    };
                })
            }
        }],
        ['div.details', {
            props: {
                style: `width: ${width}px`
            }},
            headerVt(),
            contentVt()
        ]
    ];
}


function headerVt(): u.VNode {
    return ['div.header',
        ['label',
            common.icon('info-circle'),
            ' Details'
        ],
        ['button', {
            props: {
                title: 'Copy JSON entry'
            },
            on: {
                click: copy
            }},
            common.icon('copy')
        ],
        ['button', {
            props: {
                title: 'Download JSON entry'
            },
            on: {
                click: download
            }},
            common.icon('download')
        ],
        ['button', {
            props: {
                title: 'Close and clear selection'
            },
            on: {
                click: clearSelection
            }},
            common.icon('x')
        ]
    ];
}


function contentVt(): u.VNode {
    const state = common.getState();
    const entries = state.local.selectedEntries;

    return ['div.content', entries.map(entryVt)];
}


function entryVt(entry: common.Entry): u.VNode {
    const data = entry.msg.data ?? {};
    const hatData = data['hat@1'] ?? null;
    const hatExcInfo = hatData?.exc_info;
    const hatMeta = hatData?.meta;

    const otherData = Object.entries(data).filter(([id]) => id != 'hat@1');

    return [`div.entry.severity-${entry.msg.severity.toLowerCase()}`,
        ['div.title',
            ['span', `#${entry.id}`],
            ['span', entry.msg.severity],
            ['span.timestamp', u.timestampToLocalString(entry.timestamp)]
        ],
        ['div.msg', entry.msg.msg || ''],
        (hatExcInfo ? [
            ['label', 'Exception'],
            ['pre', hatExcInfo.split('\n').map(line =>
                ['div', `${line}\n`]
            )]
        ] : []),
        sectionVt(['label', 'Source'], [
            ['Hostname', entry.msg.hostname],
            ['App name', entry.msg.app_name],
            ['Proc ID', entry.msg.procid],
            ['Location', getHatLocation(hatData)],
            ['Thread', hatData?.thread]
        ]),
        sectionVt(['label', 'Syslog'], [
            ['Message ID', entry.msg.msgid],
            ['Facility', entry.msg.facility],
            ['Sent', (entry.msg.timestamp != null ?
                u.timestampToLocalString(entry.msg.timestamp) :
                null
            )],
            ['Version', String(entry.msg.version)]
        ]),
        (hatMeta ? [
            ['label', 'Meta'],
            ['pre', JSON.stringify(decodeJson(hatMeta), null, 2)]
        ] : []),
        otherData.map(([id, params]) =>
            sectionVt(['label.sd-id', id], Object.entries(params))
        )
    ];
}


function sectionVt(
    title: u.VNode,
    fields: [string, string | null | undefined][]
): u.VNodeChild {
    const visibleFields = fields.filter(([_, value]) => value != null);
    if (visibleFields.length < 1)
        return [];

    return [
        title,
        ['div.fields', visibleFields.map(([label, value]) => [
            ['label', label],
            ['div', value]
        ])]
    ];
}


async function copy() {
    const state = common.getState();
    const entries = state.local.selectedEntries;

    try {
        await navigator.clipboard.writeText(encodeEntries(entries));
        common.notify('Copied selected entries');

    } catch {
        common.notify("Couldn't copy selected entries");
    }
}


async function download() {
    const state = common.getState();
    const entries = state.local.selectedEntries;
    const blob = new Blob([encodeEntries(entries)], {type: 'application/json'});
    const file = new File([blob], getDownloadFileName(entries));
    u.saveFile(file);
}


function getDownloadFileName(entries: common.Entry[]): string {
    const ids = entries.map(entry => entry.id).sort((a, b) => a - b);
    if (ids.length == 1)
        return `syslog-${ids[0]}.json`;

    return `syslog-${ids[0]}-${ids.at(-1)}.json`;
}


function encodeEntries(entries: common.Entry[]): string {
    return encodeJson(entries.map(encodeEntry));
}


function encodeEntry(entry: common.Entry): u.JData {
    const hatData = entry.msg.data?.['hat@1'];
    if (!hatData)
        return entry;

    const encodedHatData: Record<string, u.JData> = {...hatData};
    if (hatData.exc_info)
        encodedHatData.exc_info = hatData.exc_info.split('\n');
    if (hatData.meta)
        encodedHatData.meta = decodeJson(hatData.meta);

    return u.set(['msg', 'data', 'hat@1'], encodedHatData, entry);
}


function decodeJson(text: string): u.JData | null {
    try {
        return JSON.parse(text);
    } catch {
        return null;
    }
}


function encodeJson(data: u.JData): string {
    return JSON.stringify(data, null, 2);
}


function getHatLocation(hatData: u.JData): string | null {
    if (hatData == null)
        return null;

    const name = u.get('name', hatData);
    const funcName = u.get('funcName', hatData);
    const lineno = u.get('lineno', hatData);

    const location = [name, funcName].filter(i => i != null).join('.');
    if (lineno == null)
        return location || null;

    return `${location}:${lineno}`;
}


function clearSelection() {
    r.set(['local', 'selectedEntries'], []);
}
