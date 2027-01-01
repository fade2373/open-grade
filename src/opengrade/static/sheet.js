// 答题卡模板：上传空白卡，用鼠标给每道题画框
import { $, $$, esc, api, toast, fail, ask, pick, formOf, busy, S, load, url, qTitle } from './core.js';
let T, rev, target, sel, page = 0, saving = Promise.resolve();
const clone = () => { T = structuredClone(S.x.template); rev = S.x.template_rev; };
const targets = () => [{ id: '@mask', name: '姓名区', tip: '发给 AI 前会涂掉' }, ...S.x.rubric.questions.map(q => ({ id: q.id, name: qTitle(q), tip: q.title })), { id: '@total', name: '总分位置', tip: '导出批注时写在这里，可不画' }];
const boxesOf = id => id === '@mask' ? T.masks : id === '@total' ? (T.total ? [T.total] : []) : T.regions[id] || [];
function setBoxes(id, list) { if (id === '@mask') T.masks = list; else if (id === '@total') T.total = list.at(-1) || null; else T.regions[id] = list; }

export function render(el) {
  clone();
  if (!T.pages.length) {
    el.innerHTML = `<div class="wrap narrow"><div class="head"><div><h1>答题卡</h1><p>上传一份空白答题卡。之后每份扫描件都会自动摆正，和它对齐。</p></div></div>
      <button class="drop" data-act="upload"><b>选择空白答题卡</b><span>PDF 或图片，双面就传两页</span><span class="hint">最好是没写过字的空白卡，批注才能圈得准</span></button></div>`;
    return;
  }
  if (!target || !targets().some(t => t.id === target)) target = nextEmpty() || targets()[0].id;
  page = Math.min(page, T.pages.length - 1);
  el.innerHTML = `<div class="split"><aside class="side"><h1>给每道题画框</h1><p class="hint">选中左边一项，在卷面上拖出方框。画完自动跳到下一项。一道题分两处，就画两个框。</p>
      <div id="targets"></div><button class="link" data-act="upload">换一份答题卡</button></aside>
    <section class="canvas"><div class="bar2"><div class="tabs">${T.pages.map((_, i) => `<button data-act="page" data-i="${i}" class="${i === page ? 'on' : ''}">第 ${i + 1} 页</button>`).join('')}</div><span id="saved" class="hint"></span></div>
      <div id="paper" class="paper"><img src="/api/exams/${S.id}/template/${page}.jpg?k=${T.pages[page].file}" alt="答题卡第 ${page + 1} 页" draggable="false"><div id="layer"></div></div></section></div>`;
  list(); layer(); bind();
}
const nextEmpty = () => targets().find(t => t.id !== '@total' && !boxesOf(t.id).length)?.id;
function list() {
  $('#targets').innerHTML = targets().map(t => { const n = boxesOf(t.id).length; return `<button class="target ${t.id === target ? 'on' : ''} ${n ? 'ok' : ''}" data-act="target" data-id="${esc(t.id)}"><em>${n ? '✓' : ''}</em><span><b>${esc(t.name)}</b><small>${esc(t.tip || '')}</small></span>${n > 1 ? `<small>${n} 处</small>` : ''}</button>`; }).join('');
}
function layer() {
  $('#layer').innerHTML = targets().flatMap(t => boxesOf(t.id).map((b, i) => b.page !== page ? '' : `<div class="rbox ${t.id[0] === '@' ? 'aux' : ''} ${t.id === target ? 'cur' : ''} ${sel?.id === t.id && sel.i === i ? 'sel' : ''}" data-id="${esc(t.id)}" data-i="${i}" style="left:${b.x * 100}%;top:${b.y * 100}%;width:${b.w * 100}%;height:${b.h * 100}%"><span>${esc(t.name)}</span><button data-act="drop" aria-label="删除这个框">×</button><i></i></div>`)).join('');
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
          const list0 = target === '@total' ? [] : boxesOf(from);
          setBoxes(from, [...list0, box]); sel = null;
          if (!list0.length) target = nextEmpty() || from;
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
      rev = (await api(url('/template'), { method: 'PUT', body: { rev, regions: body.regions, masks: body.masks, total: body.total } })).rev;
      S.x.template = body; S.x.template_rev = rev;
      if ($('#saved')) $('#saved').textContent = '已自动保存';
      document.dispatchEvent(new Event('og:top'));
    } catch (e) { fail(e); if (e.status === 409) { await load(); render($('#view')); } }
  });
}
export const leave = async () => { await saving; };
export function key(e) {
  if ((e.key === 'Delete' || e.key === 'Backspace') && sel) { e.preventDefault(); remove(sel.id, sel.i); }
}
function remove(id, i) { setBoxes(id, boxesOf(id).filter((_, j) => j !== i)); target = id; sel = null; save(); list(); layer(); }
export const actions = {
  async upload(el) {
    if (S.x.papers.length) return toast('已经导入试卷，不能换答题卡。可以新建一场考试', 'bad');
    if (T.pages.length && !await ask('换一份答题卡？', '现在画好的框会清空。', '更换', true)) return;
    const files = await pick('.pdf,image/*,.zip', true);
    if (files.length) await busy(el, async () => { await api(url('/template/pages'), { form: formOf(files) }); page = 0; target = null; await load(); render($('#view')); });
  },
  page(el) { page = +el.dataset.i; sel = null; render($('#view')); },
  target(el) { target = el.dataset.id; const b = boxesOf(target)[0]; sel = null; if (b && b.page !== page) { page = b.page; render($('#view')); } else { list(); layer(); } },
  drop(el) { const b = el.closest('.rbox'); remove(b.dataset.id, +b.dataset.i); },
};
