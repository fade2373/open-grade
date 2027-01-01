// 界面零件。新页面请优先用这里的，写法见 docs/界面规范.md
import { esc } from './core.js';
import { tr } from './i18n.js';
const P = {
  check: '<path d="M5 12.5l4.500 4.500L19 7"/>', pen: '<path d="M4.500 19.500l1-4L16 5l3 3L8.500 18.500z"/>', trash: '<path d="M5 7h14M10 7V4.500h4V7M7 7l.8 12.500h8.400L17 7"/>',
  spark: '<path d="M12 4l1.800 5.200L19 11l-5.200 1.800L12 18l-1.800-5.200L5 11l5.200-1.800z"/>', table: '<rect x="4" y="5" width="16" height="14" rx="1.500"/><path d="M4 10h16M4 14.500h16M10 5v14"/>',
  choice: '<circle cx="7" cy="8" r="2.500"/><circle cx="7" cy="16" r="2.500"/><path d="M13 8h7M13 16h7"/>', fill: '<path d="M4 17h16M8 13V7M6 7h4"/>', lines: '<path d="M5 7h14M5 12h14M5 17h8"/>', draw: '<path d="M4 19L18 5M18 5h-5M18 5v5M4 19h16"/>',
  note: '<path d="M6 4h9l4 4v12H6zM15 4v4h4M9 12h6M9 16h4"/>', people: '<circle cx="9" cy="9" r="3"/><path d="M3.500 19c.6-3.300 2.700-5 5.500-5s4.900 1.700 5.500 5M15 6.500a3 3 0 0 1 0 5.200M17 14.500c2 .6 3.200 2 3.600 4.500"/>',
  stack: '<path d="M7 8h12v12H7zM5 17V5h11"/>', shield: '<path d="M12 4l7 2.500v5c0 4.300-2.800 7.300-7 8.500-4.200-1.200-7-4.200-7-8.500v-5z"/>', down: '<path d="M12 4v11M8 11.500l4 4 4-4M5 19.500h14"/>', print: '<path d="M7 9V4h10v5M7 17H4V9.500h16V17h-3M7 14h10v6H7z"/>',
  screen: '<rect x="3.500" y="5" width="17" height="11.500" rx="1.500"/><path d="M12 16.500V20M8.500 20h7"/>',
  page: '<path d="M6 4h12v16H6zM9 8h6M9 12h6"/>', plus: '<path d="M12 5v14M5 12h14"/>', expand: '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>', help: '<circle cx="12" cy="12" r="8.500"/><path d="M9.700 9.500a2.300 2.300 0 1 1 3.200 2.100c-.6.300-.9.800-.9 1.600M12 16.500v.1"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>', order: '<path d="M4 7h3M4 12h3M4 17h3M11 7h9M11 12h9M11 17h9"/>', bubble: '<rect x="4" y="5" width="7" height="4.500" rx="2.200"/><rect x="13" y="5" width="7" height="4.500" rx="2.200" fill="currentColor"/><rect x="4" y="14" width="7" height="4.500" rx="2.200" fill="currentColor"/><rect x="13" y="14" width="7" height="4.500" rx="2.200"/>',
  digits: '<path d="M5 8l2-1.500V17M12 8.500c0-2.600 4-2.600 4 0 0 2-4 4.500-4 8.500h4.500"/>', cloud: '<path d="M7 18a4 4 0 0 1-.5-8A5.500 5.500 0 0 1 17 9.500a4.300 4.300 0 0 1 0 8.500z"/>', plug: '<path d="M9 4v4M15 4v4M6.500 8h11v3.500a5.500 5.500 0 0 1-11 0zM12 17v4"/>',
};
export const icon = n => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${P[n] || P.plug}</svg>`;
// 加减器。点击触发 actions.step，参数在 dataset：k 名称，i/j 序号，d 增减
export const stepper = (k, value, before, unit, i = '', j = '') => `<span class="stepper">${before ? `<small>${esc(before)}</small>` : ''}<button type="button" data-act="step" data-k="${k}" data-i="${i}" data-j="${j}" data-d="-1" aria-label="${tr`减`}">−</button><output>${esc(value)}${unit ? ` ${esc(unit)}` : ''}</output><button type="button" data-act="step" data-k="${k}" data-i="${i}" data-j="${j}" data-d="1" aria-label="${tr`加`}">＋</button></span>`;
// 几选一。点击触发 actions.seg，参数 k 名称，v 取值
export const segmented = (k, options, value, i = '') => `<span class="seg" role="group">${Object.entries(options).map(([v, t]) => `<button type="button" data-act="seg" data-k="${k}" data-i="${i}" data-v="${v}" class="${v === value ? 'on' : ''}" aria-pressed="${v === value}">${esc(t)}</button>`).join('')}</span>`;
// 不常用的操作收在这里：[[动作, 文字, 附加属性]]
export const menu = items => items.length ? `<details class="menu"><summary aria-label="${tr`更多`}" title="${tr`更多`}">⋯</summary><div>${items.map(([act, text, extra = '']) => `<button type="button" data-act="${act}" ${extra}>${esc(text)}</button>`).join('')}</div></details>` : '';
export const redock = () => document.dispatchEvent(new Event('og:dock'));
document.addEventListener('click', e => document.querySelectorAll('details.menu[open]').forEach(d => { if (!d.contains(e.target) || e.target.closest('[data-act]')) d.open = false; }));
