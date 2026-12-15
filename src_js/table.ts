import * as u from '@hat-open/util';
import r from '@hat-open/renderer';

import * as common from './common.js';


const minColumnWidth = 2;

const keySelectOffsets: Record<string, number> = {
    ArrowDown: 1,
    ArrowUp: -1,
    PageDown: 20,
    PageUp: -20
};


export function tableVt(): u.VNode {
    const state = common.getState();

    const columns = state.local.table.columns;
    const entries = (state.remote ? state.remote.entries : [] as const);
    const selectedEntries = state.local.selectedEntries;
    const selectedEntryIds = selectedEntries.map(entry => entry.id);

    const visibleColumns = columns.filter(column => column.visible);
    const fillColumns = (visibleColumns.some(column => column.fill) ?
        visibleColumns.filter(column => column.fill) :
        visibleColumns.slice(-1)
    );
    const minTableWidth = visibleColumns.reduce(
        (acc, column) => acc + column.width,
        0
    );

    return ['div.table',
        ['table', {
            props: {
                style: `min-width: ${minTableWidth}rem;`
            }},
            ['thead', {
                props: {
                    tabIndex: 1
                }},
                ['tr',
                    columns.map(column => headerCellVt(
                        column,
                        fillColumns.includes(column)
                    ))
                ]
            ],
            ['tbody', {
                props: {
                    tabIndex: 1
                },
                on: {
                    keydown: (evt: KeyboardEvent) => {
                        if (evt.key in keySelectOffsets) {
                            selectRelativeEntries(
                                keySelectOffsets[evt.key],
                                evt.ctrlKey || evt.shiftKey
                            );
                            evt.preventDefault();

                        } else if (evt.key == 'ArrowLeft') {
                            common.navigate('previous');
                            focusTableBody();

                        } else if (evt.key == 'ArrowRight') {
                            common.navigate('next');
                            focusTableBody();

                        } else if (evt.key == 'Escape') {
                            r.set(['local', 'selectedEntries'], []);
                        }
                    }
                },
                hook: {
                    insert: (vnode: any) =>
                        vnode.elm.focus({preventScroll: true})
                }},
                entries.map(entry => [`tr#entry-${entry.id}`, {
                    class: {
                        [`severity-${entry.msg.severity.toLowerCase()}`]: true,
                        selected: u.contains(entry.id, selectedEntryIds)
                    },
                    props: {
                        tabIndex: 1
                    },
                    on: {
                        click: (evt: MouseEvent) => selectEntry(
                            entry,
                            evt.ctrlKey || evt.shiftKey
                        )
                    }},
                    columns.map(column => bodyCellVt(entry, column))
                ])
            ]
        ],
        (entries.length < 1 ? emptyVt() : [])
    ];
}


function emptyVt(): u.VNode {
    if (common.getActiveFilters().length < 1)
        return ['div.empty', 'No entries yet'];

    return ['div.empty',
        ['div', 'No entries match the active filters'],
        ['button', {
            on: {
                click: common.clearFilter
            }},
            common.icon('trash'),
            ' Clear filters'
        ]
    ];
}


function headerCellVt(column: common.Column, fill: boolean): u.VNodeChild {
    if (!column.visible)
        return [];

    return [`th.col-${column.name}`, {
        props: {
            style: (fill ? '' : `width: ${column.width}rem;`)
        }},
        ['div',
            ['div.content', filterVt(column)],
            resizerVt(column)
        ]
    ];
}


function bodyCellVt(entry: common.Entry, column: common.Column): u.VNodeChild {
    if (!column.visible)
        return [];

    const value = u.get(column.path, entry);
    const text = valueToString(column.type, value);

    return [`td.col-${column.name}`,
        ['div',
            (column.name == 'msg' && hasExcInfo(entry) ?
                common.icon('bug') :
                []),
            ['div.content', {
                props: {
                    title: text
                }},
                text
            ],
            (column.name == 'timestamp' ? ([
                ['entry_timestamp_from', 'arrow-bar-to-up', 'Set as timestamp from'],
                ['entry_timestamp_to', 'arrow-bar-to-down', 'Set as timestamp to']
            ] as const).map(([name, icon, title]) => ['button.filter', {
                props: {
                    title: title
                },
                on: {
                    click: (evt: Event) => {
                        evt.stopPropagation();
                        common.setFilterValue(name, entry.timestamp);
                    }
                }},
                common.icon(icon)
            ]) : []),
            resizerVt(column)
        ]
    ];
}


function resizerVt(column: common.Column): u.VNode {
    return ['div.resizer', {
        on: {
            mousedown: u.draggerMouseDownHandler(evt => {
                let el = evt.target as HTMLElement | null;
                while (el && el.tagName != 'TH' && el.tagName != 'TD')
                    el = el.parentNode as HTMLElement | null;
                if (!el)
                    return null;

                const remSize = parseFloat(
                    getComputedStyle(document.documentElement).fontSize
                );
                const initWidth = el.offsetWidth / remSize;

                return (_, dx) => setColumnWidth(
                    column.name,
                    Math.max(initWidth + dx / remSize, minColumnWidth)
                );
            })
        }
    }];
}


function filterVt(column: common.Column): u.VNodeChild {
    if (column.name == 'timestamp')
        return filterTimestampVt();

    if (column.filter == null)
        return ['label', column.label];

    if (column.filter == 'facility' || column.filter == 'severity')
        return filterSelectVt(column.filter, column.label);

    return filterTextVt(column.filter, column.label);
}


function filterTimestampVt(): u.VNodeChild {
    const state = common.getState();
    const filter = state.local.filter;
    const from = filter.entry_timestamp_from ?? null;
    const to = filter.entry_timestamp_to ?? null;

    return [
        ['button.timestamps', {
            attrs: {
                popovertarget: 'timestamps'
            },
            props: {
                title: 'Timestamp'
            }},
            common.icon('calendar'),
            ['span', timestampsToString(from, to)]
        ],
        ['div#timestamps.timestamps', {
            attrs: {
                popover: 'auto'
            },
            on: {
                toggle: common.onPopoverToggle
            }},
            datetimePickerVt(
                'From',
                from,
                timestamp => common.setFilterValue('entry_timestamp_from', timestamp)
            ),
            datetimePickerVt(
                'To',
                to,
                timestamp => common.setFilterValue('entry_timestamp_to', timestamp)
            )
        ]
    ];
}


function timestampsToString(from: number | null, to: number | null): string {
    const fromStr = (from != null ? timestampToShortString(from) : null);
    const toStr = (to != null ? timestampToShortString(to) : null);

    if (fromStr && toStr)
        return `${fromStr} - ${toStr}`;

    if (fromStr)
        return `From ${fromStr}`;

    if (toStr)
        return `To ${toStr}`;

    return 'Any time';
}


function timestampToShortString(timestamp: number): string {
    return u.timestampToLocalString(timestamp).slice(0, 16);
}


function filterSelectVt(
    key: 'facility' | 'severity', label: string
): u.VNode {
    const state = common.getState();
    const filter = state.local.filter;
    const value = filter[key] || '';
    const options = [
        '',
        ...(key == 'facility' ? common.facilities : common.severities)
    ];

    const changeCb = (evt: Event) => {
        const value = (evt.target as HTMLSelectElement).value;
        common.setFilterValue(key, (value || null) as common.Filter[typeof key]);
    };

    return ['select', {
        props: {
            title: label
        },
        on: {
            change: changeCb
        }},
        options.map(option => ['option', {
            attrs: {
                value: option
            },
            props: {
                selected: option == value
            }},
            option || label
        ])
    ];
}


function filterTextVt(key: common.FilterValueName, label: string): u.VNode {
    const state = common.getState();
    const filter = state.local.filter;
    const value = filter[key] || '';

    const changeCb = (evt: Event) => {
        const value = (evt.target as HTMLInputElement).value;
        common.setFilterValue(key, value || null);
    };

    return ['input', {
        props: {
            type: 'text',
            value: value,
            placeholder: label,
            title: label
        },
        on: {
            change: changeCb
        }
    }];
}


function datetimePickerVt(
    label: string, timestamp: number | null, cb: (timestamp: number | null) => void
): u.VNodeChild {
    return [
        ['label', label],
        ['input', {
            props: {
                type: 'datetime-local',
                value: (timestamp != null ? timestampToShortString(timestamp) : '')
            },
            on: {
                change: (evt: Event) => cb(
                    timestampFromValue((evt.target as HTMLInputElement).value)
                )
            }
        }]
    ];
}


function hasExcInfo(entry: common.Entry): boolean {
    return u.get(['msg', 'data', 'hat@1', 'exc_info'], entry) != null;
}


function valueToString(type: common.ColumnType, value: u.JData): string {
    if (type == 'string' && u.isString(value)) {
        return value;

    } else if (type == 'number' && u.isNumber(value)) {
        return String(value);

    } else if (type == 'timestamp' && u.isNumber(value)) {
        return u.timestampToLocalString(value);

    } else if (type == 'json' && value != null) {
        return JSON.stringify(value);
    }

    return '';
}


function setColumnWidth(name: common.ColumnName, width: number) {
    const columns = common.getState().local.table.columns;

    r.set(['local', 'table', 'columns'], columns.map(column =>
        (column.name == name ? {...column, width: width} : column)
    ));
}


function selectEntry(entry: common.Entry, multiple: boolean) {
    const selectedEntries = common.getState().local.selectedEntries;
    const isSelected = selectedEntries.some(i => i.id == entry.id);

    if (!multiple) {
        r.set(['local', 'selectedEntries'], [entry]);

    } else if (isSelected) {
        r.set(['local', 'selectedEntries'],
              selectedEntries.filter(i => i.id != entry.id));

    } else {
        r.set(['local', 'selectedEntries'], [...selectedEntries, entry]);
    }

    focusEntry(entry);
}


function selectRelativeEntries(offset: number, multiple: boolean) {
    const state = common.getState();
    const entries = state.remote?.entries ?? [];
    const selectedEntries = state.local.selectedEntries;

    if (entries.length < 1) {
        r.set(['local', 'selectedEntries'], []);
        return;
    }

    const selectedIndexes = selectedEntries
        .map(entry => entries.findIndex(i => i.id == entry.id))
        .filter(index => index >= 0);

    if (selectedIndexes.length < 1) {
        const entry = entries[offset > 0 ? 0 : entries.length - 1];
        r.set(['local', 'selectedEntries'],
              (multiple ? [...selectedEntries, entry] : [entry]));
        focusEntry(entry);
        return;
    }

    const lastIndex = (offset > 0 ?
        Math.max(...selectedIndexes) :
        Math.min(...selectedIndexes));
    const index = Math.min(Math.max(lastIndex + offset, 0), entries.length - 1);

    if (!multiple) {
        r.set(['local', 'selectedEntries'], [entries[index]]);

    } else {
        const newEntries = (offset > 0 ?
            entries.slice(lastIndex + 1, index + 1) :
            entries.slice(index, lastIndex).reverse());
        r.set(['local', 'selectedEntries'], [...selectedEntries, ...newEntries]);
    }

    focusEntry(entries[index]);
}


function focusEntry(entry: common.Entry) {
    const elm = document.getElementById(`entry-${entry.id}`);
    if (!elm)
        return;

    elm.focus();
}


function focusTableBody() {
    const tableElm = document.querySelector('body > .main > .table');
    if (!tableElm)
        return;

    tableElm.scrollTop = 0;

    const tbodyElm = tableElm.querySelector('tbody');
    if (tbodyElm)
        tbodyElm.focus({preventScroll: true});
}


function timestampFromValue(value: string): number | null {
    if (value.length < 1)
        return null;

    const date = new Date(value);
    return date.getTime() / 1000;
}
