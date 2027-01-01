// 复核台：看图、按键给分、保存成功才前进。蓝色是 AI 建议，红色是教师定分。
import { $, $$, esc, fmt, range, api, toast, fail, busy, dialog, S, load, url, nameOf, qTitle, pTitle, cropUrl, READER, STATUS, SOURCE } from './core.js';

let Q, filter = 'todo', mode = 'one', list = [], at = 0, row = 0, zoom = 1, near = false, drawing = false, saving = false, undo = [], typed = '', typing, skip = new Set(), groupPoint;
const cell = (pid, p) => S.x.cells[`${pid}/${p.id}`];
const question = () => S.x.rubric.questions.find(q => q.id === Q);
const open = c => c.score === null && c.source !== 'held';
const TEST = { todo: open, held: c => c.source === 'held', done: c => c.source === 'teacher', all: () => true };
const FILTERS = { todo: '待定', held: '暂留', done: '已改', all: '全部' };
const matches = (pid, q, f) => q.points.some(p => TEST[f](cell(pid, p)));
const count = (q, f) => S.x.papers.filter(p => matches(p.id, q, f)).length;

export function render(el, _, keep) {
  const x = S.x;
  if (!x.papers.length || !x.rubric.questions.length) {
    el.innerHTML = `<div class="empty"><h2>还没有可复核的试卷</h2><p>先准备好评分标准、答题卡和试卷。</p></div>`;
    return;
  }
  if (!question()) { Q = (x.rubric.questions.find(q => count(q, 'todo')) || x.rubric.questions[0]).id; filter = count(question(), 'todo') ? 'todo' : 'all'; }
  if (!keep) undo = [];
  relist();
  el.innerHTML = `<div class="desk"><aside class="qnav" id="qnav" aria-label="题目"></aside><section class="stagebox" id="stagebox"></section><aside class="info" id="info"></aside></div>`;
  draw();
}
function relist(pid) {
  list = S.x.papers.filter(p => matches(p.id, question(), filter)).map(p => p.id);
  at = Math.max(0, pid ? list.indexOf(pid) : 0);
  firstRow();
}
function firstRow() {
  const pts = question().points, i = list[at] ? pts.findIndex(p => TEST[filter === 'all' ? 'todo' : filter](cell(list[at], p))) : 0;
  row = Math.max(0, i);
}
function draw() { nav(); mode === 'one' ? stage() : groups(); info(); }
function nav() {
  $('#qnav').innerHTML = S.x.rubric.questions.map(q => { const n = count(q, 'todo'); return `<button data-act="q" data-id="${esc(q.id)}" class="${q.id === Q ? 'on' : ''}"><b>${esc(qTitle(q))}</b>${n ? `<small>${n}</small>` : '<small class="ok">✓</small>'}</button>`; }).join('');
}
function bar() {
  const q = question();
  return `<div class="bar2"><div class="tabs">${Object.entries(FILTERS).map(([k, n]) => `<button data-act="filter" data-id="${k}" class="${k === filter && mode === 'one' ? 'on' : ''}">${n} ${count(q, k)}</button>`).join('')}</div>
    <button data-act="mode" class="${mode === 'group' ? 'on' : ''}" title="把写得一样的放在一起，一次定分">同类作答</button><span class="grow"></span>`;
}
/* ---------- 单份 ---------- */
function stage() {
  const pid = list[at], q = question(), box = $('#stagebox');
  if (!pid) {
    const next = S.x.rubric.questions.find(a => count(a, 'todo'));
    box.innerHTML = `${bar()}</div><div class="empty"><h2>${filter === 'todo' ? `${esc(qTitle(q))}都定完了` : '这一栏是空的'}</h2><p>${next ? '' : Object.values(S.x.cells).some(c => c.source === 'held') ? '只剩暂留的了，记得回头处理。' : '全部题目都定分了。'}</p>
      ${next ? `<button class="primary big" data-act="q" data-id="${esc(next.id)}">去${esc(qTitle(next))}（${count(next, 'todo')} 份）</button>` : `<a class="btn primary big" href="#/e/${S.id}/results">看成绩</a>`}</div>`;
    return;
  }
  const paper = S.x.papers.find(p => p.id === pid), t = S.x.totals[pid].questions[q.id];
  box.innerHTML = `${bar()}<button data-act="zoom" data-z="-1" aria-label="缩小">−</button><button data-act="zoom" data-z="1" aria-label="放大">＋</button><button data-act="near" class="${near ? 'on' : ''}" title="空格键">看周边</button><button data-act="whole">整页</button><button data-act="draw" class="${drawing ? 'on' : ''}" title="批注会圈在这里。圈得不对，按 C 自己拖一个">改圈</button></div>
    <div class="stage ${drawing ? 'drawing' : ''}" id="stage"><div id="shotbox"><div id="ring"></div><img id="shot" alt="${pid} ${esc(qTitle(q))}的作答" draggable="false" src="${cropUrl(pid, q.id, near ? '&near=true' : '')}"></div></div>
    <div class="score"><div class="who"><b>${pid}</b><span>${esc(nameOf(paper))}</span><span class="sub">本题 <b>${range(t)}</b> / ${fmt(q.points.reduce((a, p) => a + p.max, 0))}</span><span class="grow"></span><span class="sub">${at + 1} / ${list.length}</span></div>
      <div class="rows" style="--n:${q.points.length}">${q.points.map((p, i) => line(pid, p, i)).join('')}</div></div>
    <div class="film" id="film">${list.map((id, i) => `<button data-act="go" data-i="${i}" class="${i === at ? 'on' : ''}"><img loading="lazy" alt="" src="${cropUrl(id, q.id, '&w=240')}"><span>${id.slice(1)}</span>${badge(id, q)}</button>`).join('')}</div>`;
  const img = $('#shot');
  img.onload = fit;
  drag($('#stage'));
  ring();
  $('#film .on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
  const ahead = list[at + 1]; // 预取下一份，翻页不等图
  if (ahead) new Image().src = cropUrl(ahead, q.id);
}
function badge(pid, q) {
  const cs = q.points.map(p => cell(pid, p));
  if (cs.some(c => c.source === 'held')) return '<em class="held">留</em>';
  if (cs.some(open)) return '<em class="todo"></em>';
  return `<em class="${cs.some(c => c.source === 'teacher') ? 'me' : 'ai'}">${fmt(cs.reduce((a, c) => a + c.score, 0))}</em>`;
}
function line(pid, p, i) {
  const c = cell(pid, p), mine = c.source === 'teacher';
  const many = p.levels.length > 12;
  return `<div class="line ${i === row ? 'on' : ''}" data-act="row" data-i="${i}"><b class="pt">${esc(pTitle(p))}</b><div class="lv ${many ? 'many' : ''}">${p.levels.map(n => `<button data-act="score" data-i="${i}" data-n="${n}" class="${mine && c.score === n ? 'me' : ''} ${!mine && c.suggest === n ? 'ai' : ''}">${fmt(n)}</button>`).join('')}</div>
    <span class="src ${c.source}">${mine ? `已定 ${fmt(c.score)} 分` : c.source === 'held' ? '暂留' : c.score !== null ? `${SOURCE[c.source]} ${fmt(c.score)} 分` : SOURCE[c.source]}</span>
    ${mine ? `<button class="link" data-act="clear" data-i="${i}">撤回</button>` : `<button class="link" data-act="hold" data-i="${i}">${c.source === 'held' ? '取消暂留' : '暂留'}</button>`}</div>`;
}
function info() {
  const q = question(), p = mode === 'group' ? S.byPoint[groupPoint] : q.points[row], pid = mode === 'one' ? list[at] : null, c = pid && cell(pid, p);
  const reads = c ? Object.entries(c.reads) : [];
  $('#info').innerHTML = `<section><h4>${esc(qTitle(q))}${q.points.length > 1 ? ` · ${esc(pTitle(p))}` : ''} <span>${p.levels.length > 8 ? `0–${fmt(p.max)}` : p.levels.map(fmt).join(' / ')} 分</span></h4>${q.stem ? `<p class="stem">${esc(q.stem)}</p>` : ''}
      ${p.answer ? `<dl><dt>答案</dt><dd>${esc(p.answer)}</dd></dl>` : ''}${p.criterion ? `<dl><dt>判据</dt><dd>${esc(p.criterion)}</dd></dl>` : ''}</section>
    ${c ? `<section><h4>AI 的意见</h4>${reads.length ? reads.map(([k, r]) => `<div class="read ${r.fresh ? '' : 'stale'}"><header><b>${READER[k]}</b><span>${r.score === null ? STATUS[r.status] : fmt(r.score) + ' 分'}</span>${r.fresh && r.score !== null && c.source !== 'teacher' ? `<button data-act="take" data-k="${k}"><kbd>${{ A: 'Q', B: 'W', C: 'E' }[k]}</kbd>采纳</button>` : ''}</header>
        <p class="quote">${r.text ? esc(r.text) : '<i>空白</i>'}</p>${r.reason ? `<p>${esc(r.reason)}</p>` : ''}${r.doubt ? `<p class="doubt">${esc(r.doubt)}</p>` : ''}${r.fresh ? '' : '<p class="doubt">标准或图片已变，这条作废</p>'}</div>`).join('') : '<p class="hint">还没有 AI 判读，可以直接给分。</p>'}
      ${c.mark?.by === 'teacher' ? '<p class="hint">批注圈是你画的。<button class="link" data-act="unring">改回 AI 的位置</button></p>' : c.score !== null && c.score < p.max && !(c.mark && (c.mark.ink || c.score === 0)) ? '<p class="hint">没找到作答位置，扣分会写在题旁。按 <kbd>C</kbd> 可以自己圈。</p>' : ''}
      <button class="link" data-act="history">修改记录</button></section>` : ''}
    <section class="keys"><h4>快捷键</h4>${mode === 'one' ? '<p><kbd>0</kbd>–<kbd>9</kbd> 给分 <kbd>↵</kbd> 采纳建议</p><p><kbd>S</kbd> 暂留 <kbd>Z</kbd> 撤销 <kbd>空格</kbd> 看周边</p><p><kbd>←</kbd><kbd>→</kbd> 换份 <kbd>↑</kbd><kbd>↓</kbd> 换小问 <kbd>C</kbd> 改圈</p>' : '<p><kbd>Z</kbd> 撤销上一步</p><p>点图可以把个别试卷排除在外</p>'}</section>`;
}
function fit() {
  const img = $('#shot'), s = $('#stage');
  if (!img?.naturalWidth) return;
  const base = Math.min((s.clientWidth - 32) / img.naturalWidth, (s.clientHeight - 32) / img.naturalHeight, 1.6);
  $('#shotbox').style.width = Math.round(img.naturalWidth * base * zoom) + 'px';
}
addEventListener('resize', () => $('#shot') && fit());
/* ---------- 批注圈：整页坐标和题图坐标互换，规则同后端 imaging.crop ---------- */
function parts() {
  const pad = near ? .05 : .006, pages = S.x.template.pages;
  let top = 0;
  const list = S.x.template.regions[Q].map(b => {
    const { w, h } = pages[b.page], r = { page: b.page, x0: Math.max(0, Math.round((b.x - pad) * w)), y0: Math.max(0, Math.round((b.y - pad) * h)), x1: Math.min(w, Math.round((b.x + b.w + pad) * w)), y1: Math.min(h, Math.round((b.y + b.h + pad) * h)), w, h, top };
    top += r.y1 - r.y0 + 12;
    return r;
  });
  return { list, W: Math.max(...list.map(r => r.x1 - r.x0)), H: top - 12 };
}
function ring() {
  const el = $('#ring'), p = question().points[row], m = list[at] && cell(list[at], p).mark;
  if (!el) return;
  const { list: ps, W, H } = parts(), r = m && ps.find(a => a.page === m.page && (m.y + m.h / 2) * a.h >= a.y0 && (m.y + m.h / 2) * a.h <= a.y1);
  el.className = r ? m.by + (m.ink ? '' : ' blank') : '';
  if (r) el.style.cssText = `left:${(m.x * r.w - r.x0) / W * 100}%;top:${(m.y * r.h - r.y0 + r.top) / H * 100}%;width:${m.w * r.w / W * 100}%;height:${m.h * r.h / H * 100}%`;
}
function drawRing(el, e) { // 在图上拖一个框，松手即保存
  const box = $('#shotbox').getBoundingClientRect(), at2 = ev => [Math.min(1, Math.max(0, (ev.clientX - box.left) / box.width)), Math.min(1, Math.max(0, (ev.clientY - box.top) / box.height))];
  const [x, y] = at2(e), g = $('#ring');
  let q = [x, y];
  el.onpointermove = ev => { q = at2(ev); g.className = 'teacher'; g.style.cssText = `left:${Math.min(x, q[0]) * 100}%;top:${Math.min(y, q[1]) * 100}%;width:${Math.abs(q[0] - x) * 100}%;height:${Math.abs(q[1] - y) * 100}%`; };
  el.onpointerup = el.onpointercancel = () => {
    el.onpointermove = el.onpointerup = el.onpointercancel = null;
    drag(el);
    const { list: ps, W, H } = parts(), mid = (y + q[1]) / 2 * H, r = ps.findLast(a => mid >= a.top) || ps[0];
    const b = { page: r.page, x: (Math.min(x, q[0]) * W + r.x0) / r.w, y: (Math.min(y, q[1]) * H - r.top + r.y0) / r.h, w: Math.abs(q[0] - x) * W / r.w, h: Math.abs(q[1] - y) * H / r.h };
    if (b.w < .006 || b.h < .006) return ring();
    saveMark(b);
  };
}
async function saveMark(box) {
  const pid = list[at], p = question().points[row];
  try { cell(pid, p).mark = (await api(url('/marks'), { body: { paper: pid, point: p.id, box } })).mark; drawing = false; stage(); info(); toast(box ? '已改圈，只影响批注，不影响分数' : '已改回 AI 的位置', 'good'); } catch (e) { fail(e); ring(); }
}
function drag(el) {
  let s;
  el.onpointerdown = e => {
    if (drawing) { el.setPointerCapture(e.pointerId); return drawRing(el, e); } s = [e.clientX + el.scrollLeft, e.clientY + el.scrollTop]; el.setPointerCapture(e.pointerId); };
  el.onpointermove = e => { if (s) { el.scrollLeft = s[0] - e.clientX; el.scrollTop = s[1] - e.clientY; } };
  el.onpointerup = el.onpointercancel = () => s = null;
  el.ondblclick = () => { zoom = zoom > 1 ? 1 : 2; fit(); };
  el.onwheel = e => { if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoom = Math.min(6, Math.max(1, zoom * (e.deltaY < 0 ? 1.12 : 1 / 1.12))); fit(); } };
}
/* ---------- 保存 ---------- */
function retotal(pid) {
  const t = S.x.totals[pid], zero = { low: 0, high: 0, pending: 0 };
  Object.assign(t, zero);
  for (const q of S.x.rubric.questions) {
    const b = t.questions[q.id] = { ...zero };
    for (const p of q.points) { const c = cell(pid, p); for (const k of [b, t]) { k.low += c.score ?? 0; k.high += c.score ?? p.max; k.pending += c.score === null ? 1 : 0; } }
  }
}
async function commit(items, remember = true) { // items: [{pid, p, action, score}]
  if (saving || !items.length) return false;
  saving = true;
  $('#stagebox').classList.add('saving');
  const before = items.map(({ pid, p }) => { const c = cell(pid, p); return { pid, p, action: c.source === 'teacher' ? 'score' : c.source === 'held' ? 'hold' : 'clear', score: c.source === 'teacher' ? c.score : null }; });
  try {
    const { saved } = await api(url('/decisions'), { body: { items: items.map(({ pid, p, action, score }) => ({ paper: pid, point: p.id, revision: cell(pid, p).revision, action, score: score ?? null })) } });
    if (items.some(i => i.action === 'clear')) await load(); // 撤回后要重新合并 AI 建议
    else for (const s of saved) { Object.assign(S.x.cells[`${s.paper}/${s.point}`], { revision: s.revision, source: s.action === 'hold' ? 'held' : 'teacher', score: s.score }); retotal(s.paper); }
    if (remember) undo.push(before);
    document.dispatchEvent(new Event('og:top'));
    return true;
  } catch (e) {
    fail(e);
    if (e.status === 409) { await load().catch(fail); draw(); }
    return false;
  } finally { saving = false; $('#stagebox')?.classList.remove('saving'); }
}
async function give(i, action, score) {
  const pid = list[at], q = question();
  if (!pid) return;
  row = i;
  if (!await commit([{ pid, p: q.points[i], action, score }])) return;
  if (action === 'clear') return draw();
  const test = TEST[filter === 'held' ? 'held' : 'todo'];
  const nextRow = filter === 'done' || filter === 'all' ? (i + 1 < q.points.length ? i + 1 : -1) : q.points.findIndex((p, j) => j > i && test(cell(pid, p)));
  if (nextRow >= 0) { row = nextRow; return draw(); }
  const more = list.findIndex((id, j) => j > at && (filter === 'done' || filter === 'all' || matches(id, q, filter)));
  if (more >= 0) { at = more; firstRow(); return draw(); }
  relist(); // 到头了：回看列表里跳过的，没有就显示完成
  if (filter === 'done' || filter === 'all') { at = list.length - 1; toast('这一栏到头了'); }
  draw();
}
function move(d) { if (list[at + d]) { at += d; zoom = 1; firstRow(); draw(); } }
async function back() {
  const last = undo.at(-1);
  if (!last) return toast('没有可撤销的操作');
  if (!await commit(last, false)) return;
  undo.pop();
  if (mode === 'one') {
    Q = S.byPoint[last[0].p.id].q.id;
    if (!matches(last[0].pid, question(), filter)) filter = 'all';
    relist(last[0].pid);
    row = question().points.findIndex(p => p.id === last[0].p.id);
  }
  draw(); toast(last.length > 1 ? `已撤销 ${last.length} 处` : '已撤销');
}
const adopt = () => { const p = question().points[row], c = list[at] && cell(list[at], p); if (!c || c.source === 'teacher') return; c.suggest === null ? toast('两阅不一致，没有统一建议，请看图给分') : give(row, 'score', c.suggest); };
function digit(ch) { // 支持 1.5、12 这类多位分值：还有更长的可能时稍等一下
  clearTimeout(typing);
  typed += ch;
  const lv = question().points[row].levels.map(fmt), exact = lv.includes(typed), longer = lv.some(s => s !== typed && s.startsWith(typed));
  const done = () => { const n = +typed; typed = ''; give(row, 'score', n); };
  if (exact && !longer) done();
  else if (longer) typing = setTimeout(() => exact ? done() : typed = '', 650);
  else { toast(`没有 ${typed} 分这一档`); typed = ''; }
}
export function key(e) {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (k === 'z') { e.preventDefault(); return back(); }
  if (mode !== 'one' || !list[at]) return;
  const n = question().points.length, take = { q: 'A', w: 'B', e: 'C' }[k];
  const fn = /^[0-9.]$/.test(k) ? () => digit(k) : take ? () => actions.take({ dataset: { k: take } }) : {
    enter: adopt, s: () => give(row, 'hold'), arrowleft: () => move(-1), arrowright: () => move(1), ' ': () => actions.near(),
    arrowup: () => { row = (row + n - 1) % n; draw(); }, arrowdown: () => { row = (row + 1) % n; draw(); }, h: () => actions.history(), c: () => actions.draw(), escape: () => drawing && actions.draw(),
  }[k];
  if (fn && !(e.target.closest('button,a') && (k === 'enter' || k === ' ') && e.target.closest('#qnav,#top,.info'))) { e.preventDefault(); fn(); }
}
/* ---------- 同类作答 ---------- */
function closeup(pid, q, m) { // 有定位就放大到那几个字，没有就看整题
  const t = m && S.x.template.pages[m.page], pages = S.x.papers.find(p => p.id === pid).pages;
  if (!t) return cropUrl(pid, q.id, '&w=420');
  const cx = (m.x + m.w / 2) * t.w, cy = (m.y + m.h / 2) * t.h, h = Math.max(m.h * t.h * 1.5, m.w * t.w * 1.25 / 1.9, t.w / 16), w = h * 1.9;
  const b = { page: m.page, x: Math.max(0, cx - w / 2) / t.w, y: Math.max(0, cy - h / 2) / t.h };
  b.w = Math.min(1 - b.x, w / t.w); b.h = Math.min(1 - b.y, h / t.h);
  return `/api/exams/${S.id}/papers/${pid}/area.jpg?${new URLSearchParams(Object.entries(b).map(([k, v]) => [k, +v.toFixed(4)]))}&k=${pages[m.page].key}`;
}
const norm = s => String(s).replace(/[\s,，.。、;；]/g, '').toLowerCase();
function buckets(p) {
  const map = new Map();
  for (const paper of S.x.papers) {
    const c = cell(paper.id, p), r = ['C', 'A', 'B'].map(k => c.reads[k]).find(a => a?.fresh);
    const texts = [...new Set(['A', 'B'].map(k => c.reads[k]).filter(a => a?.fresh).map(a => norm(a.text)))];
    const id = !r ? '还没判' : texts.length > 1 ? '两阅识读不同，请单独看' : r.status === 'blank' ? '空白' : texts[0] || '没有识读文字';
    const g = map.get(id) || map.set(id, { id, text: r && texts.length < 2 && r.text ? r.text : id, mixed: !r || texts.length > 1, items: [] }).get(id);
    g.items.push({ pid: paper.id, c });
  }
  return [...map.values()].sort((a, b) => a.mixed - b.mixed || b.items.length - a.items.length);
}
function groups() {
  const q = question();
  if (!q.points.some(p => p.id === groupPoint)) groupPoint = (q.points.find(p => S.x.papers.some(a => open(cell(a.id, p)))) || q.points[0]).id;
  const p = S.byPoint[groupPoint];
  $('#stagebox').innerHTML = `${bar()}</div>${q.points.length > 1 ? `<div class="tabs sub">${q.points.map(a => `<button data-act="gp" data-id="${esc(a.id)}" class="${a.id === groupPoint ? 'on' : ''}">${esc(pTitle(a))}</button>`).join('')}</div>` : ''}
    <div class="groups">${buckets(p).map((g, i) => {
    const free = g.items.filter(x => x.c.source !== 'teacher' && !skip.has(`${x.pid}/${p.id}`)), mine = g.items.filter(x => x.c.source === 'teacher').length;
    return `<section class="card group"><header><div><h3>${esc(g.text)}</h3><small>${g.items.length} 份${mine ? `，${mine} 份已定` : ''}${g.mixed ? '' : `，将定 ${free.length} 份`}</small></div>
        ${g.mixed ? '<span class="hint">不能整组定分</span>' : `<div class="lv">${p.levels.slice(0, 14).map(n => `<button data-act="bulk" data-g="${i}" data-n="${n}" ${free.length ? '' : 'disabled'} class="${free.length && free.every(x => x.c.suggest === n) ? 'ai' : ''}">${fmt(n)}</button>`).join('')}</div>`}</header>
      <div class="thumbs">${g.items.map(x => { const t = x.c.source === 'teacher', out = skip.has(`${x.pid}/${p.id}`); return `<button data-act="${g.mixed || t ? 'jump' : 'skip'}" data-id="${x.pid}" class="${out ? 'out' : ''}"><img loading="lazy" alt="${x.pid}" src="${closeup(x.pid, q, x.c.mark)}"><span>${x.pid}</span>${t ? `<em class="me">${fmt(x.c.score)}</em>` : x.c.score === null ? '<em class="todo"></em>' : `<em class="ai">${fmt(x.c.score)}</em>`}${out ? '<i>已排除</i>' : ''}</button>`; }).join('')}</div></section>`;
  }).join('')}</div>`;
}
export const actions = {
  q(el) { Q = el.dataset.id; filter = count(question(), 'todo') ? 'todo' : 'all'; zoom = 1; relist(); draw(); $('#view').focus({ preventScroll: true }); },
  filter(el) { mode = 'one'; filter = el.dataset.id; relist(); draw(); },
  mode() { mode = mode === 'one' ? 'group' : 'one'; skip.clear(); relist(); draw(); },
  go(el) { at = +el.dataset.i; zoom = 1; firstRow(); draw(); },
  row(el) { row = +el.dataset.i; $$('.line').forEach((l, i) => l.classList.toggle('on', i === row)); ring(); info(); },
  draw() { drawing = !drawing; stage(); if (drawing) toast('在图上拖一个框，圈住要批注的地方'); },
  unring: () => saveMark(null),
  score: el => give(+el.dataset.i, 'score', +el.dataset.n),
  hold(el) { const i = +el.dataset.i; return give(i, cell(list[at], question().points[i]).source === 'held' ? 'clear' : 'hold'); },
  clear: el => give(+el.dataset.i, 'clear'),
  take(el) { const c = cell(list[at], question().points[row]), r = c.reads[el.dataset.k]; if (r?.fresh && r.score !== null && c.source !== 'teacher') return give(row, 'score', r.score); },
  zoom(el) { zoom = Math.min(6, Math.max(1, zoom * (el.dataset.z > 0 ? 1.35 : 1 / 1.35))); fit(); },
  near() { near = !near; stage(); },
  whole() {
    const paper = S.x.papers.find(p => p.id === list[at]), page = S.x.template.regions[Q]?.[0]?.page || 0;
    dialog(`<div class="head2"><h2>${paper.id} ${esc(nameOf(paper))}</h2><button data-close class="icon" aria-label="关闭">×</button></div><div class="tabs sub0"><button class="on" data-k="page">原卷</button><button data-k="marked">批注预览</button></div><div class="pages one">${[page, ...paper.pages.map((_, i) => i).filter(i => i !== page)].map(i => `<figure><img data-n="${i}" src="/api/exams/${S.id}/papers/${paper.id}/page/${i}.jpg?k=${paper.pages[i].key}" alt="第 ${i + 1} 页"></figure>`).join('')}</div>`, 'wide');
    $$('#dialog [data-k]').forEach(b => b.onclick = () => { $$('#dialog [data-k]').forEach(a => a.classList.toggle('on', a === b)); $$('#dialog img').forEach(m => m.src = `/api/exams/${S.id}/papers/${paper.id}/${b.dataset.k}/${m.dataset.n}.jpg?t=${Date.now()}`); });
  },
  async history() {
    const p = question().points[row], h = await api(url(`/history?paper=${list[at]}&point=${encodeURIComponent(p.id)}`)), time = s => s.slice(0, 16).replace('T', ' ');
    dialog(`<h2>${list[at]} · ${esc(pTitle(p))} 的修改记录</h2><div class="log">${h.decisions.map(d => `<p><time>${time(d.created)}</time><b class="me">${{ score: `定 ${fmt(d.score)} 分`, hold: '暂留', clear: '撤回定分' }[d.action]}</b>${esc(d.note)}</p>`).join('') || '<p class="hint">你还没有改过这一处。</p>'}
      ${h.reads.map(r => `<p><time>${time(r.created)}</time><b class="ai">${READER[r.reader]} ${r.score === null ? STATUS[r.status] : fmt(r.score) + ' 分'}</b>${esc(r.model)}</p>`).join('')}</div><footer><button data-close>关闭</button></footer>`, 'small');
  },
  gp(el) { groupPoint = el.dataset.id; skip.clear(); draw(); },
  skip(el) { const k = `${el.dataset.id}/${groupPoint}`; skip.has(k) ? skip.delete(k) : skip.add(k); groups(); },
  jump(el) { mode = 'one'; filter = 'all'; relist(el.dataset.id); row = question().points.findIndex(p => p.id === groupPoint); draw(); },
  bulk: el => busy(el, async () => {
    const p = S.byPoint[groupPoint], g = buckets(p)[el.dataset.g], n = +el.dataset.n;
    const items = g.items.filter(x => x.c.source !== 'teacher' && !skip.has(`${x.pid}/${p.id}`)).map(x => ({ pid: x.pid, p, action: 'score', score: n }));
    if (await commit(items)) { draw(); toast(`「${g.text.slice(0, 12)}」${items.length} 份都定为 ${fmt(n)} 分`, 'good', { label: '撤销', run: back }); }
  }),
};
