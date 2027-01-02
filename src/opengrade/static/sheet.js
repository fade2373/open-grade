// 答题卡模板：上传空白卡，用鼠标给每道题画框
import { $, esc, api, toast, fail, ask, dialog, pick, formOf, busy, S, load, url, qTitle, icon, menu, segmented, stepper, redock, tr } from './core.js';
let T, rev, target, sel, page = 0, saving = Promise.resolve(), bubbles = {};
const clone = () => { T = structuredClone(S.x.template); rev = S.x.template_rev; };
const targets = () => [{ id: '@mask', name: tr`姓名区`, tip: tr`会遮住，不给 AI 看` }, { id: '@number', name: tr`考号区`, tip: tr`用来认人`, opt: true }, ...S.x.rubric.questions.map(q => ({ id: q.id, name: qTitle(q), tip: q.title })), { id: '@total', name: tr`总分位置`, tip: tr`总分写在这`, opt: true }];
const boxesOf = id => id === '@mask' ? T.masks : id === '@total' ? (T.total ? [T.total] : []) : id === '@number' ? (T.number ? [T.number] : []) : T.regions[id] || [];
function setBoxes(id, list) { if (id === '@mask') T.masks = list; else if (id === '@total') T.total = list.at(-1) || null; else if (id === '@number') { const b = list.at(-1); T.number = b ? { kind: 'bubble', digits: 8, ...T.number, ...b } : null; } else T.regions[id] = list; }

export function render(el) {
  clone();
  if (!T.pages.length) {
    el.innerHTML = `<div class="ask"><h1>${tr`放一张空白答题卡`}</h1><button class="dropzone" data-act="upload">${icon('page')}<b>${tr`选文件`}</b><span>${tr`PDF 或照片，双面放两页`}</span></button></div>`;
    return;
  }
  if (!target || !targets().some(t => t.id === target)) target = nextEmpty() || targets()[0].id;
  page = Math.min(page, T.pages.length - 1);
  el.innerHTML = `<div class="split"><aside class="side"><div id="targets"></div></aside><section class="canvas"><div class="prompt" id="prompt"></div>
      <div id="paper" class="paper"><img src="/api/exams/${S.id}/template/${page}.jpg?k=${T.pages[page].file}" alt="${tr`答题卡第 ${page + 1} 页`}" draggable="false"><div id="layer"></div></div></section></div>`;
  list(); layer(); bind(); look();
}
// 程序从卡上认到的填涂格，标出题号和选项，老师扫一眼就知道认得对不对
async function look() {
  ({ bubbles } = await api(url('/bubbles')).catch(() => ({ bubbles: {} })));
  if ($('#layer')) { list(); layer(); }
}
const nextEmpty = () => targets().find(t => !['@total', '@number'].includes(t.id) && !boxesOf(t.id).length)?.id;
export const next = () => { if (!T?.pages.length) return null; const left = targets().filter(t => !t.opt && !boxesOf(t.id).length); return left.length ? { label: tr`下一步：放卷子`, off: true, note: tr`还有 ${left.length} 处没圈` } : { label: tr`下一步：放卷子`, href: `#/e/${S.id}/papers` }; };
function list() {
  const all = targets(), must = all.filter(t => !t.opt), opt = all.filter(t => t.opt), now = all.find(t => t.id === target);
  const row = t => { const n = boxesOf(t.id).length; return `<button class="target ${t.id === target ? 'on' : ''} ${n ? 'ok' : ''}" data-act="target" data-id="${esc(t.id)}"><em>${n ? '✓' : ''}</em>${esc(t.name)}</button>`; };
  $('#targets').innerHTML = must.map(row).join('') + `<span class="sep">${tr`可以不圈`}</span>` + opt.map(row).join('');
  const done = boxesOf(target).length, kind = target === '@number' && T.number;
  $('#prompt').innerHTML = `<div class="say">${done ? `<b>${esc(now.name)}</b>${kind ? '' : tr`圈好了`}` : `${tr`拖一个框，圈住`} <b>${esc(now.name)}</b>`}${done || !now.id.startsWith('@') ? '' : `<small>${esc(now.tip)}</small>`}${bubbles[target] ? `<small>${tr`认出 ${bubbles[target].cells.length} 道填涂题，程序直接读`}</small>` : ''}${kind ? `${segmented('kind', { bubble: tr`填涂`, write: tr`手写` }, T.number.kind)}${stepper('digits', T.number.digits, '', tr`位`)}` : ''}</div>
    ${must.some(t => !boxesOf(t.id).length) ? `<button class="autobox" data-act="auto">${icon('spark')}${tr`让 AI 圈`}</button>` : ''}${T.pages.length > 1 ? `<span class="seg">${T.pages.map((_, i) => `<button data-act="page" data-i="${i}" class="${i === page ? 'on' : ''}">${T.pages.length === 2 ? [tr`正面`, tr`反面`][i] : i + 1}</button>`).join('')}</span>` : ''}${menu([['upload', tr`换一张答题卡`]])}`;
  redock();
}
function layer() {
  $('#layer').innerHTML = targets().flatMap(t => boxesOf(t.id).map((b, i) => b.page !== page ? '' : `<div class="rbox ${t.id[0] === '@' ? 'aux' : ''} ${t.id === target ? 'cur' : ''} ${sel?.id === t.id && sel.i === i ? 'sel' : ''}" data-id="${esc(t.id)}" data-i="${i}" style="left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%">${t.id === '@number' && T.number.kind === 'bubble' ? `<svg viewBox="0 0 ${T.number.digits} 10" preserveAspectRatio="none">${Array.from({ length: T.number.digits - 1 }, (_, i) => `<path d="M${i + 1} 0V10"/>`).join('')}${Array.from({ length: 9 }, (_, i) => `<path d="M0 ${i + 1}H${T.number.digits}"/>`).join('')}</svg>` : ''}<span>${esc(t.name)}</span><button data-act="drop" aria-label="${tr`删除这个框`}">×</button><i></i></div>`)).join('') + Object.entries(bubbles).filter(([, b]) => b.page === page).flatMap(([id, b]) => { const pts = S.x.rubric.questions.find(q => q.id === id)?.points || []; return b.cells.flatMap((row, n) => row.map((c, k) => `<b class="bub" style="left:${c[0] * 100}%;top:${c[1] * 100}%;width:${c[2] * 100}%;height:${c[3] * 100}%">${esc(pts[n]?.id || '')}${String.fromCharCode(65 + k)}</b>`)); }).join('');
}
function bind() {
  const layerEl = $('#layer');
  layerEl.onpointerdown = e => {
    if (e.target.closest('button')) return;
    e.preventDefault();
    const r = layerEl.getBoundingClientRect(), at = ev => ({ x: Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height)) });
    const s = at(e), hit = e.target.closest('.rbox');
    let box, mode, start, from;
    if (hit) {
      target = hit.dataset.id; sel = { id: target, i: +hit.dataset.i };
      box = boxesOf(target)[sel.i]; mode = e.target.tagName === 'I' ? 'size' : 'move'; start = { ...box };
    } else { from = target; box = { page, ...s, w: 0, h: 0 }; mode = 'new'; }
    layerEl.setPointerCapture(e.pointerId);
    let ghost = null, moved = false;
    layerEl.onpointermove = ev => {
      const p = at(ev); moved = true;
      if (mode === 'new') {
        Object.assign(box, { x: Math.min(s.x, p.x), y: Math.min(s.y, p.y), w: Math.abs(p.x - s.x), h: Math.abs(p.y - s.y) });
        ghost ||= layerEl.appendChild(Object.assign(document.createElement('div'), { className: 'rbox cur' }));
        ghost.style.cssText = `left:${box.x * 100}%;top:${box.y * 100}%;width:${box.w * 100}%;height:${box.h * 100}%`;
      } else {
        if (mode === 'move') { box.x = Math.min(1 - box.w, Math.max(0, start.x + p.x - s.x)); box.y = Math.min(1 - box.h, Math.max(0, start.y + p.y - s.y)); }
        else { box.w = Math.max(.01, Math.min(1 - box.x, start.w + p.x - s.x)); box.h = Math.max(.01, Math.min(1 - box.y, start.h + p.y - s.y)); }
        layer();
      }
    };
    layerEl.onpointerup = layerEl.onpointercancel = () => {
      layerEl.onpointermove = layerEl.onpointerup = layerEl.onpointercancel = null;
      if (mode === 'new') {
        if (box.w > .02 && box.h > .008) {
          const list0 = ['@total', '@number'].includes(from) ? [] : boxesOf(from);
          setBoxes(from, [...list0, box]); sel = null;
          if (!list0.length && from !== '@number') target = nextEmpty() || from;
          save();
        }
      } else if (moved) save();
      list(); layer();
    };
  };
}
function save() { // 串行保存，始终用最新版本号
  const body = structuredClone(T);
  saving = saving.then(async () => {
    try {
      const r = await api(url('/template'), { method: 'PUT', body: { rev, regions: body.regions, masks: body.masks, total: body.total, number: body.number } });
      rev = r.rev;
      if (r.number && T.number && r.number.digits !== body.number.digits) { T.number.digits = r.number.digits; toast(tr`数出来考号是 ${r.number.digits} 位`, 'good'); }
      S.x.template = { ...body, number: r.number }; S.x.template_rev = rev;
      document.dispatchEvent(new Event('og:top'));
      look();
    } catch (e) { fail(e); if (e.status === 409) { await load(); render($('#view')); } }
  });
}
export const leave = async () => { await saving; };
export function key(e) {
  if ((e.key === 'Delete' || e.key === 'Backspace') && sel) { e.preventDefault(); remove(sel.id, sel.i); }
}
function remove(id, i) { setBoxes(id, boxesOf(id).filter((_, j) => j !== i)); target = id; sel = null; save(); list(); layer(); }
export const actions = {
  seg(b) { T.number.kind = b.dataset.v; save(); list(); layer(); },
  step(b) { T.number.digits = Math.min(20, Math.max(1, T.number.digits + +b.dataset.d)); save(); list(); layer(); },
  async upload(el) {
    if (S.x.papers.length) return toast(tr`已经导入试卷，不能换答题卡。可以新建一场考试`, 'bad');
    if (T.pages.length && !await ask(tr`换一份答题卡？`, tr`圈好的框会清空。`, tr`更换`, true)) return;
    const files = await pick('.pdf,image/*,.zip', true);
    if (files.length) await busy(el, async () => { await api(url('/template/pages'), { form: formOf(files) }); page = 0; target = null; await load(); render($('#view')); });
  },
  async auto() {
    if (!(await api('/settings')).readers.A) { if (await ask(tr`要先接一个 AI`, tr`接好以后回到这里，就能让 AI 圈了。`, tr`去接 AI`)) location.hash = '#/settings/models'; return; }
    const w = dialog(`<div class="waiting"><span class="spin"></span><h2>${tr`正在找每道题的位置…`}</h2><p>${tr`一般不到一分钟`}</p></div>`, 'small');
    try {
      const d = await api(url('/template/draft'), { method: 'POST' });
      for (const [id, list] of Object.entries(d.regions)) if (!boxesOf(id).length) setBoxes(id, list);   // 已经圈好的不动
      if (!T.masks.length) T.masks = d.masks;
      T.number ||= d.number;
      sel = null; target = nextEmpty() || targets()[0].id; page = 0; save(); await saving; w.close(); render($('#view'));
      toast(tr`圈好了，看看每道题都包住了没有`, 'good');
    } catch (e) { w.close(); fail(e); }
  },
  page(el) { page = +el.dataset.i; sel = null; render($('#view')); },
  target(el) { target = el.dataset.id; const b = boxesOf(target)[0]; sel = null; if (b && b.page !== page) { page = b.page; render($('#view')); } else { list(); layer(); } },
  drop(el) { const b = el.closest('.rbox'); remove(b.dataset.id, +b.dataset.i); },
};
