import * as u from '@hat-open/util';
import r from '@hat-open/renderer';

import * as common from './common.js';


type SelectMode = 'select' | 'extend' | 'toggle' | 'focus';


const minColumnWidth = 2;


export function tableVt(): u.VNode {
    const state = common.getState();

    const columns = state.local.table.columns;
    const entries = state.remote?.entries ?? [];
    const selectedEntryIds = state.local.selectedEntries.map(entry => entry.id);
    const tabEntryId = (
        entries.some(entry => entry.id == state.local.focusedEntryId) ?
            state.local.focusedEntryId :
            entries[0]?.id
    );

    const visibleColumns = columns.filter(column => column.visible);
    const fillColumn = (
        visibleColumns.filter(column => column.fill).at(-1) ??
        visibleColumns.at(-1)
    );
    const minTableWidth = visibleColumns.reduce(
        (acc, column) => acc + column.width,
        0
    );

    return ['div.table',
        ['table', {
            props: {
                style: `min-width: ${minTableWidth}rem;`
            },
            attrs: {
                'role': 'grid',
                'aria-multiselectable': 'true',
                'aria-label': 'Entries'
            }},
            ['thead',
                ['tr',
                    columns.map(column => headerCellVt(
                        column,
                        column == fillColumn
                    ))
                ]
            ],
            ['tbody', {
                props: {
                    tabIndex: -1
                },
                on: {
                    keydown: onTableBodyKeyDown
                },
                hook: {
                    insert: (vnode: any) =>
                        vnode.elm.focus({preventScroll: true})
                }},
                entries.map(entry => rowVt(
                    entry,
                    columns,
                    u.contains(entry.id, selectedEntryIds),
                    entry.id == tabEntryId
                ))
            ]
        ],
        (entries.length < 1 ? emptyVt() : [])
    ];
}


function rowVt(
    entry: common.Entry,
    columns: common.Column[],
    selected: boolean,
    tabbable: boolean
): u.VNode {
    return [`tr#entry-${entry.id}`, {
        class: {
            [`severity-${entry.msg.severity.toLowerCase()}`]: true,
            selected: selected
        },
        props: {
            tabIndex: (tabbable ? 0 : -1)
        },
        attrs: {
            'aria-selected': String(selected)
        },
        on: {
            click: (evt: MouseEvent) => onEntryClick(evt, entry)
        },
        hook: {
            destroy: (vnode: any) => {
                if (vnode.elm == document.activeElement)
                    setTimeout(common.focusTable);
            }
        }},
        columns.map(column => bodyCellVt(entry, column))
    ];
}


function emptyVt(): u.VNode {
    if (common.getActiveFilters().length < 1)
        return ['div.empty', 'No entries yet'];

    return ['div.empty',
        ['div', 'No entries match the active filters'],
        ['button', {
            on: {
                click: () => {
                    common.clearFilter();
                    common.focusTable();
                }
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
    const excType = (column.name == 'msg' ? getExcType(entry) : null);

    return [`td.col-${column.name}`,
        ['div',
            ['div.content', {
                props: {
                    title: text
                }},
                text
            ],
            (excType != null ?
                ['span.exc', {
                    props: {
                        title: `Exception: ${excType}`
                    }},
                    excType
                ] :
                []),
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
                const el = (evt.target as HTMLElement).closest('th, td');
                if (!(el instanceof HTMLElement))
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
        ['div#timestamps', {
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
                change: (evt: Event) => {
                    const value = (evt.target as HTMLInputElement).value;
                    cb(value ? new Date(value).getTime() / 1000 : null);
                }
            }
        }]
    ];
}


function getExcType(entry: common.Entry): string | null {
    const excInfo = entry.msg.data?.['hat@1']?.exc_info;
    if (excInfo == null)
        return null;

    const lastLine = excInfo.trim().split('\n').at(-1) ?? '';
    return lastLine.split(':')[0].trim() || 'Exception';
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


function onEntryClick(evt: MouseEvent, entry: common.Entry) {
    let mode: SelectMode = 'select';
    if (evt.shiftKey) {
        mode = 'extend';
    } else if (evt.ctrlKey || evt.metaKey) {
        mode = 'toggle';
    }

    const entries = common.getState().remote?.entries ?? [];
    const index = entries.findIndex(i => i.id == entry.id);
    if (index >= 0)
        focusEntryIndex(index, mode);
}


function onTableBodyKeyDown(evt: KeyboardEvent) {
    const ctrl = evt.ctrlKey || evt.metaKey;

    let mode: SelectMode = 'select';
    if (evt.shiftKey) {
        mode = 'extend';
    } else if (ctrl) {
        mode = 'focus';
    }

    const entries = common.getState().remote?.entries ?? [];
    const index = getFocusedEntryIndex();
    const pageRowCount = getPageRowCount();

    if (evt.key == 'ArrowDown') {
        focusEntryIndex((index < 0 ? 0 : index + 1), mode);

    } else if (evt.key == 'ArrowUp') {
        focusEntryIndex((index < 0 ? entries.length - 1 : index - 1), mode);

    } else if (evt.key == 'PageDown') {
        focusEntryIndex(Math.max(index, 0) + pageRowCount, mode);

    } else if (evt.key == 'PageUp') {
        focusEntryIndex(Math.max(index, 0) - pageRowCount, mode);

    } else if (evt.key == 'Home') {
        focusEntryIndex(0, mode);

    } else if (evt.key == 'End') {
        focusEntryIndex(entries.length - 1, mode);

    } else if (evt.key == ' ') {
        focusEntryIndex(Math.max(index, 0), 'toggle');

    } else if (ctrl && evt.key == 'a') {
        const state = common.getState();
        common.setSelection(entries, state.local.focusedEntryId,
                            state.local.anchorEntryId);

    } else if (ctrl && evt.key == 'c') {
        common.copySelectedEntries();

    } else if (evt.key == 'ArrowLeft') {
        common.navigate('previous');
        focusTableBody();

    } else if (evt.key == 'ArrowRight') {
        common.navigate('next');
        focusTableBody();

    } else if (evt.key == 'Escape') {
        common.clearSelection();

    } else {
        return;
    }

    evt.preventDefault();
}


function focusEntryIndex(index: number, mode: SelectMode) {
    const state = common.getState();
    const entries = state.remote?.entries ?? [];
    if (entries.length < 1)
        return;

    const entryIndex = Math.min(Math.max(index, 0), entries.length - 1);
    const entry = entries[entryIndex];
    const selectedEntries = state.local.selectedEntries;
    const anchorEntryId = state.local.anchorEntryId;

    if (mode == 'select') {
        common.setSelection([entry], entry.id, entry.id);

    } else if (mode == 'toggle') {
        const isSelected = selectedEntries.some(i => i.id == entry.id);
        common.setSelection(
            (isSelected ?
                selectedEntries.filter(i => i.id != entry.id) :
                [...selectedEntries, entry]),
            entry.id,
            entry.id
        );

    } else if (mode == 'extend') {
        const anchorIndex = entries.findIndex(i => i.id == anchorEntryId);
        const fromIndex = (anchorIndex < 0 ? entryIndex : anchorIndex);
        common.setSelection(
            entries.slice(Math.min(fromIndex, entryIndex),
                          Math.max(fromIndex, entryIndex) + 1),
            entry.id,
            entries[fromIndex].id
        );

    } else {
        common.setSelection(selectedEntries, entry.id, anchorEntryId);
    }

    focusEntry(entry);
}


function getFocusedEntryIndex(): number {
    const state = common.getState();
    const entries = state.remote?.entries ?? [];
    return entries.findIndex(entry => entry.id == state.local.focusedEntryId);
}


function getPageRowCount(): number {
    const tableElm = document.querySelector('body > .main > .table');
    const theadElm = tableElm?.querySelector('thead');
    const rowElm = tableElm?.querySelector('tbody > tr') as HTMLElement | null;
    if (!tableElm || !theadElm || !rowElm)
        return 1;

    const height = tableElm.clientHeight - theadElm.offsetHeight;
    return Math.max(Math.floor(height / rowElm.offsetHeight) - 1, 1);
}


function focusEntry(entry: common.Entry) {
    document.getElementById(`entry-${entry.id}`)?.focus();
}


function focusTableBody() {
    const tableElm = document.querySelector('body > .main > .table');
    if (!tableElm)
        return;

    tableElm.scrollTop = 0;
    common.focusTable();
}
