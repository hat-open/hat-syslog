import * as juggler from '@hat-open/drivers/juggler';
import * as u from '@hat-open/util';
import r from '@hat-open/renderer';


export const facilities = [
    'KERNEL',
    'USER',
    'MAIL',
    'SYSTEM',
    'AUTHORIZATION1',
    'INTERNAL',
    'PRINTER',
    'NETWORK',
    'UUCP',
    'CLOCK1',
    'AUTHORIZATION2',
    'FTP',
    'NTP',
    'AUDIT',
    'ALERT',
    'CLOCK2',
    'LOCAL0',
    'LOCAL1',
    'LOCAL2',
    'LOCAL3',
    'LOCAL4',
    'LOCAL5',
    'LOCAL6',
    'LOCAL7'
] as const;

export const severities = [
    'EMERGENCY',
    'ALERT',
    'CRITICAL',
    'ERROR',
    'WARNING',
    'NOTICE',
    'INFORMATIONAL',
    'DEBUG'
] as const;

export const columnNames = [
    'id',
    'timestamp',
    'facility',
    'severity',
    'version',
    'msg_timestamp',
    'hostname',
    'app_name',
    'procid',
    'msgid',
    'data',
    'msg',
] as const;


export type Facility = (typeof facilities)[number];

export type Severity = (typeof severities)[number];

export type ColumnName = (typeof columnNames)[number];

export type Filter = {
    max_results?: number;
    last_id?: number;
    entry_timestamp_from?: number;
    entry_timestamp_to?: number;
    facility?: Facility;
    severity?: Severity;
    hostname?: string;
    app_name?: string;
    procid?: string;
    msgid?: string;
    msg?: string;
};

export type Msg = {
    facility: Facility;
    severity: Severity;
    version: number;
    timestamp?: number;
    hostname?: string;
    app_name?: string;
    procid?: string;
    msgid?: string;
    data?: Record<string, Record<string, string>>;
    msg?: string;
};

export type Entry = {
    id: number;
    timestamp: number;
    msg: Msg;
};

export type FilterValueName = Exclude<keyof Filter, 'last_id'>;

export type ActiveFilter = {
    name: FilterValueName;
    label: string;
    value: string;
};

export type ColumnType = 'string' | 'number' | 'timestamp' | 'json';

export type Column = {
    name: ColumnName;
    type: ColumnType;
    label: string;
    path: u.JPath;
    filter: FilterValueName | null;
    visible: boolean;
    width: number;
    fill: boolean;
};

export type Table = {
    columns: Column[];
};

export type Details = {
    width: number;
};

export type LocalState = {
    table: Table;
    details: Details;
    pageLastIds: number[];
    filter: Filter;
    selectedEntries: Entry[];
    focusedEntryId: number | null;
    anchorEntryId: number | null;
};

export type RemoteState = {
    filter: Filter;
    entries: Entry[];
    first_id?: number;
    last_id?: number;
};

export type State = {
    local: LocalState;
    remote: RemoteState | null;
};

export type NavigateDirection = 'first' | 'previous' | 'next';


export const defaultFilter: Filter = {
    max_results: 50
};

export const defaultTable: Table = {
    columns: [
        {
            name: 'id',
            type: 'number',
            label: 'ID',
            path: 'id',
            filter: null,
            visible: true,
            width: 3,
            fill: false
        },
        {
            name: 'timestamp',
            type: 'timestamp',
            label: 'Timestamp',
            path: 'timestamp',
            filter: null,
            visible: true,
            width: 14.5,
            fill: false
        },
        {
            name: 'facility',
            type: 'string',
            label: 'Facility',
            path: ['msg', 'facility'],
            filter: 'facility',
            visible: false,
            width: 6,
            fill: false
        },
        {
            name: 'severity',
            type: 'string',
            label: 'Severity',
            path: ['msg', 'severity'],
            filter: 'severity',
            visible: true,
            width: 7.5,
            fill: false
        },
        {
            name: 'version',
            type: 'number',
            label: 'Version',
            path: ['msg', 'version'],
            filter: null,
            visible: false,
            width: 4,
            fill: false
        },
        {
            name: 'msg_timestamp',
            type: 'timestamp',
            label: 'Sent',
            path: ['msg', 'timestamp'],
            filter: null,
            visible: false,
            width: 14.5,
            fill: false
        },
        {
            name: 'hostname',
            type: 'string',
            label: 'Hostname',
            path: ['msg', 'hostname'],
            filter: 'hostname',
            visible: false,
            width: 10,
            fill: false
        },
        {
            name: 'app_name',
            type: 'string',
            label: 'App name',
            path: ['msg', 'app_name'],
            filter: 'app_name',
            visible: false,
            width: 10,
            fill: false
        },
        {
            name: 'procid',
            type: 'string',
            label: 'Proc ID',
            path: ['msg', 'procid'],
            filter: 'procid',
            visible: false,
            width: 5,
            fill: false
        },
        {
            name: 'msgid',
            type: 'string',
            label: 'Message ID',
            path: ['msg', 'msgid'],
            filter: 'msgid',
            visible: true,
            width: 12,
            fill: false
        },
        {
            name: 'data',
            type: 'json',
            label: 'Data',
            path: ['msg', 'data'],
            filter: null,
            visible: false,
            width: 12,
            fill: true
        },
        {
            name: 'msg',
            type: 'string',
            label: 'Message',
            path: ['msg', 'msg'],
            filter: 'msg',
            visible: true,
            width: 12,
            fill: true
        }
    ]
};

export const defaultDetails: Details = {
    width: 450
};

export const defaultLocalState: LocalState = {
    table: defaultTable,
    details: defaultDetails,
    pageLastIds: [],
    filter: defaultFilter,
    selectedEntries: [],
    focusedEntryId: null,
    anchorEntryId: null
};

export const defaultState: State = {
    local: defaultLocalState,
    remote: null
};


export function isColumnName(name: unknown): name is ColumnName {
    return u.isString(name) && u.contains(name, columnNames as any);
}


export function getState(): State {
    return r.get() as State;
}


export function setSelection(
    entries: Entry[], focusedEntryId: number | null, anchorEntryId: number | null
) {
    r.change(['local'], local => ({
        ...(local as LocalState),
        selectedEntries: [...entries].sort((a, b) => b.id - a.id),
        focusedEntryId: focusedEntryId,
        anchorEntryId: anchorEntryId
    }));
}


export function clearSelection() {
    setSelection([], getState().local.focusedEntryId, null);
}


export function focusTable() {
    document.querySelector<HTMLElement>('body > .main > .table tbody')
        ?.focus({preventScroll: true});
}


let app: juggler.Application;


export function init() {
    app = new juggler.Application('remote');
    (window as any).app = app;

    app.addEventListener('connected', () => {
        setRemoteFilter(getState().local.filter);
    });
}


export function toggleLive() {
    const state = getState();
    const filter = {...state.local.filter};

    if (filter.last_id == null) {
        filter.last_id = state.remote?.last_id ?? 0;
        r.set(['local', 'pageLastIds'], [filter.last_id]);

    } else {
        delete filter.last_id;
        r.set(['local', 'pageLastIds'], []);
    }

    setFilter(filter);
}


export function clearFilter() {
    const filter = getState().local.filter;

    const newFilter: Filter = {...defaultFilter};
    if (filter.max_results != null)
        newFilter.max_results = filter.max_results;
    if (filter.last_id != null)
        newFilter.last_id = filter.last_id;

    setFilter(newFilter);
}


export function setFilterValue<Key extends FilterValueName>(
    name: Key,
    value: Filter[Key] | null
) {
    const filter = {...getState().local.filter};
    if (value == null) {
        delete filter[name];
    } else {
        filter[name] = value as Filter[Key];
    }

    setFilter(filter);
}


export function moveColumn(name: ColumnName, index: number) {
    const columns = [...getState().local.table.columns];

    if (index < 0 || index > columns.length - 1)
        return;

    const oldIndex = columns.findIndex(column => column.name == name);
    if (oldIndex < 0 || oldIndex == index)
        return;

    const [column] = columns.splice(oldIndex, 1);
    columns.splice(index, 0, column);

    r.set(['local', 'table', 'columns'], columns);
}


export function canNavigate(direction: NavigateDirection): boolean {
    const state = getState();
    const localState = state.local;
    const remoteState = state.remote;
    if (!remoteState)
        return false;

    if (direction == 'next') {
        const max_results = remoteState.filter.max_results;
        if (max_results != null && remoteState.entries.length < max_results)
            return false;

        if (remoteState.first_id == null || remoteState.last_id == null)
            return false;

        const last_id = localState.filter.last_id;
        if (last_id != null && last_id <= remoteState.first_id)
            return false;

    } else if (localState.pageLastIds.length < 2) {
        return false;
    }

    return true;
}


export function navigate(direction: NavigateDirection) {
    if (!canNavigate(direction))
        return;

    const state = getState();
    let pageLastIds = state.local.pageLastIds;

    if (direction == 'first') {
        pageLastIds = [pageLastIds[0]];

    } else if (direction == 'previous') {
        pageLastIds = pageLastIds.slice(0, -1);

    } else {
        if (pageLastIds.length < 1)
            pageLastIds = [state.remote?.last_id ?? 0];

        const entries = state.remote?.entries ?? [];
        if (entries.length > 0)
            pageLastIds = [...pageLastIds, (entries.at(-1) as Entry).id];
    }

    r.set(['local', 'pageLastIds'], pageLastIds);

    const last_id = pageLastIds.at(-1) as number;
    if (state.local.filter.last_id != last_id)
        setFilter({...state.local.filter, last_id: last_id});
}


export function notify(text: string) {
    let root = document.querySelector('body > .notifications');
    if (!root) {
        root = document.createElement('div');
        root.className = 'notifications';
        document.body.appendChild(root);
    }

    const el = document.createElement('div');
    el.innerText = text;
    root.appendChild(el);

    setTimeout(() => el.remove(), 1000);
}


export async function copySelectedEntries() {
    const entries = getState().local.selectedEntries;

    try {
        await navigator.clipboard.writeText(encodeEntries(entries));
        notify('Copied selected entries');

    } catch {
        notify("Couldn't copy selected entries");
    }
}


export function encodeEntries(entries: Entry[]): string {
    return encodeJson(entries.map(encodeEntry));
}


export function decodeJson(text: string): u.JData | null {
    try {
        return JSON.parse(text);
    } catch {
        return null;
    }
}


export function encodeJson(data: u.JData): string {
    return JSON.stringify(data, null, 2);
}


export function icon(name: string): u.VNode {
    return [`span.icon.icon-${name}`, {
        style: {
            maskImage: `url(icons/${name}.svg)`
        }
    }];
}


export function onPopoverToggle(evt: Event) {
    const popup = evt.target as HTMLElement;
    const button = popup.previousElementSibling;
    if (!button)
        return;

    const rect = button.getBoundingClientRect();
    const maxLeft = window.innerWidth - popup.offsetWidth - 4;
    popup.style.top = `${rect.bottom + 2}px`;
    popup.style.left = `${Math.min(rect.left, maxLeft)}px`;
}


export function getActiveFilters(): ActiveFilter[] {
    const state = getState();
    if (!state.remote)
        return [];

    const filter = state.remote.filter;
    const activeFilters: ActiveFilter[] = [];

    for (const [name, label] of [
        ['entry_timestamp_from', 'From'],
        ['entry_timestamp_to', 'To']
    ] as const) {
        const value = filter[name];
        if (value)
            activeFilters.push({
                name: name,
                label: label,
                value: u.timestampToLocalString(value).split('.')[0]
            });
    }

    for (const column of defaultTable.columns) {
        if (column.filter == null)
            continue;

        const value = filter[column.filter];
        if (value)
            activeFilters.push({
                name: column.filter,
                label: column.label,
                value: String(value)
            });
    }

    return activeFilters;
}


function encodeEntry(entry: Entry): u.JData {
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


function setFilter(filter: Filter) {
    r.set(['local', 'filter'], filter);
    setRemoteFilter(filter);
}


async function setRemoteFilter(filter: Filter) {
    await app.send('filter', filter);
}
