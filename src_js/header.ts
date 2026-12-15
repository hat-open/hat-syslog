import * as u from '@hat-open/util';
import r from '@hat-open/renderer';

import * as common from './common.js';


export function headerVt(): u.VNode {
    const state = common.getState();
    const frozen = state.remote != null && state.remote.filter.last_id != null;
    const live = state.local.filter.last_id == null;

    return ['div.header', {
        class: {
            frozen: frozen
        }},
        columnsMenuVt(),
        activeFiltersVt(),
        ['button.live', {
            class: {
                paused: !live
            },
            props: {
                title: (live ? 'Pause live updates' : 'Resume live updates')
            },
            on: {
                click: common.toggleLive
            }},
            ['span.dot'],
            (live ? 'Live' : 'Paused')
        ],
        ['span.separator'],
        pageSizeVt(),
        ['span.separator'],
        navigationVt()
    ];
}


function columnsMenuVt(): u.VNodeChild {
    const state = common.getState();
    const columns = state.local.table.columns;

    return [
        ['button.columns', {
            attrs: {
                popovertarget: 'columns'
            },
            props: {
                title: 'Show, hide and reorder columns'
            }},
            common.icon('table-options'),
            ' Columns'
        ],
        ['div#columns.columns', {
            attrs: {
                popover: 'auto'
            },
            on: {
                toggle: common.onPopoverToggle
            }},
            ['label.title', 'Columns'],
            ['div.list', columns.map(columnsMenuItemVt)],
            ['div.footer',
                ['button.reset', {
                    on: {
                        click: onColumnsMenuReset
                    }},
                    'Reset columns'
                ]
            ]
        ]
    ];
}


function columnsMenuItemVt(
    column: common.Column, index: number, columns: common.Column[]
): u.VNode {
    const state = common.getState();
    const filter = state.local.filter;

    const isFilter = (column.filter ? filter[column.filter] != null : false);
    const canMoveDown = index < columns.length - 1;
    const canMoveUp = index > 0;

    return ['div', {
        class: {
            hidden: !column.visible
        },
        on: {
            dragover: onColumnsMenuDragOver,
            dragleave: onColumnsMenuDragLeave,
            drop: (evt: DragEvent) => onColumnsMenuDrop(evt, index)
        }},
        ['span.grip', {
            props: {
                title: 'Drag to reorder',
                draggable: true
            },
            on: {
                dragstart: (evt: DragEvent) => onColumnsMenuDragStart(evt, column.name)
            }},
            common.icon('grip-vertical')
        ],
        ['label',
            ['input', {
                props: {
                    type: 'checkbox',
                    checked: column.visible
                },
                on: {
                    change: (evt: Event) => r.set(
                        ['local', 'table', 'columns', index, 'visible'],
                        (evt.target as HTMLInputElement).checked
                    )
                }
            }],
            column.label,
            (isFilter && !column.visible ?
                ['span.warning', {
                    props: {
                        title: 'Column not visible but is used as filter'
                    }},
                    common.icon('filter'),
                    'filter'
                ] :
                [])
        ],
        ['button', {
            props: {
                title: 'Move down',
                disabled: !canMoveDown
            },
            on: {
                click: () => common.moveColumn(column.name, index + 1)
            }},
            common.icon('chevron-down')
        ],
        ['button', {
            props: {
                title: 'Move up',
                disabled: !canMoveUp
            },
            on: {
                click: () => common.moveColumn(column.name, index - 1)
            }},
            common.icon('chevron-up')
        ]
    ];
}


function onColumnsMenuReset() {
    r.set(['local', 'table'], common.defaultTable);
}


function onColumnsMenuDragStart(evt: DragEvent, name: common.ColumnName) {
    if (!evt.dataTransfer)
        return;

    evt.dataTransfer.setData('text/plain', name);
    evt.dataTransfer.effectAllowed = 'move';

    const row = (evt.target as HTMLElement).parentElement;
    if (row)
        evt.dataTransfer.setDragImage(row, 0, 0);
}


function onColumnsMenuDragOver(evt: DragEvent) {
    evt.preventDefault();
    (evt.currentTarget as HTMLElement).classList.add('drop-target');
}


function onColumnsMenuDragLeave(evt: DragEvent) {
    const row = evt.currentTarget as HTMLElement;
    if (!row.contains(evt.relatedTarget as Node | null))
        row.classList.remove('drop-target');
}


function onColumnsMenuDrop(evt: DragEvent, index: number) {
    evt.preventDefault();
    (evt.currentTarget as HTMLElement).classList.remove('drop-target');

    const name = evt.dataTransfer?.getData('text/plain');
    if (common.isColumnName(name))
        common.moveColumn(name, index);
}


function activeFiltersVt(): u.VNode {
    const activeFilters = common.getActiveFilters();

    return ['div.filters',
        activeFilters.map(({name, label, value}) => ['label.chip', {
            props: {
                title: `${label}: ${value}`,
            }},
            ['span.name', label],
            ['span.value', value],
            ['button', {
                on: {
                    click: () => common.setFilterValue(name, null)
                }},
                common.icon('x')
            ]
        ]),
        (activeFilters.length > 0 ?
            ['button.clear', {
                props: {
                    title: 'Clear filters'
                },
                on: {
                    click: common.clearFilter
                }},
                common.icon('trash')
            ] :
            []
        )
    ];
}


function pageSizeVt(): u.VNodeChild {
    const state = common.getState();
    const pageSize = String(state.local.filter.max_results);

    return [
        ['label', 'Page size'],
        ['select', {
            on: {
                change: (evt: Event) => common.setFilterValue(
                    'max_results',
                    u.strictParseInt((evt.target as HTMLInputElement).value)
                )
            }},
            ['20', '50', '100', '200'].map(value => ['option', {
                props: {
                    selected: value == pageSize
                }},
                value
            ])
        ]
    ];
}


function navigationVt(): u.VNodeChild {
    const state = common.getState();
    const pageLastIds = state.local.pageLastIds;
    const currentPage = (pageLastIds.length > 0 ? pageLastIds.length : 1);

    return [
        ['label', `Page ${currentPage}`],
        ['div.navigation',
            ([
                ['first', 'chevrons-left', 'Newest entries'],
                ['previous', 'chevron-left', 'Newer entries'],
                ['next', 'chevron-right', 'Older entries']
            ] as const).map(([direction, icon, title]) => ['button', {
                props: {
                    disabled: !common.canNavigate(direction),
                    title: title
                },
                on: {
                    click: () => common.navigate(direction)
                }},
                common.icon(icon)
            ])
        ]
    ];
}
