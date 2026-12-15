import * as u from '@hat-open/util';
import r from '@hat-open/renderer';

import * as common from './common.js';

import { headerVt } from './header.js';
import { tableVt } from './table.js';
import { detailsVt } from './details.js';


async function main() {
    const root = document.body.appendChild(document.createElement('div'));
    r.init(root, common.defaultState, mainVt);
    common.init();
}


function mainVt(): u.VNode {
    const state = common.getState();

    if (!state.remote)
        return ['div.connecting', 'Connecting to server...'];

    return ['div.main',
        headerVt(),
        tableVt(),
        detailsVt()
    ];
}


window.addEventListener('load', main);
(window as any).r = r;
(window as any).u = u;
