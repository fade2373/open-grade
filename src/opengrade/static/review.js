// 复核台：看图、按键给分、保存成功才前进。蓝色是 AI 建议，红色是教师定分。
import { $, $$, esc, fmt, range, api, toast, fail, busy, dialog, S, load, url, nameOf, qTitle, pTitle, cropUrl, READER, STATUS, SOURCE, icon, menu, tr, lang } from './core.js';

let Q, filter = 'todo', mode = 'one', list = [], at = 0, row = 0, zoom = 1, near = false, drawing = false, saving = false, undo = [], typed = '', typing, skip = new Set(), groupPoint;
const cell = (pid, p) => S.x.cells[`${pid}/${p.id}`];
const question = () => S.x.rubric.questions.find(q => q.id === Q);
const open = c => c.score === null && c.source !== 'held';
const TEST = { todo: open, held: c => c.source === 'held', done: c => c.source === 'teacher', all: () => true };
const FILTERS = { todo: tr`待定`, held: tr`暂留的`, done: tr`我改过的`, all: tr`全部` };
const matches = (pid, q, f) => q.points.some(p => TEST[f](cell(pid, p)));
const count = (q, f) => S.x.papers.filter(p => matches(p.id, q, f)).length;

export function render(el, want = [], keep) {
  const x = S.x;
  if (!x.papers.length || !x.rubric.questions.length) {
    el.innerHTML = `<div class="ask"><h1>${tr`还没有卷子`}</h1><a class="btn primary huge" href="#/e/${S.id}/papers">${tr`去放卷子`}</a></div>`;
    return;
  }
  if (!question()) { Q = (x.rubric.questions.find(q => count(q, 'todo')) || x.rubric.questions[0]).id; filter = count(question(), 'todo') ? 'todo' : 'all'; }
  if (!keep) undo = [];
  relist();
  const [wq, wp, wt] = want; // 从进度图点过来，直达那一处
  if (wp && x.papers.some(p => p.id === wp) && x.rubric.questions.some(q => q.id === wq)) { Q = wq; mode = 'one'; filter = 'all'; relist(wp); row = Math.max(0, question().points.findIndex(p => p.id === wt)); }
  el.innerHTML = `<div class="desk"><aside class="qnav" id="qnav" aria-label="${tr`题目`}"></aside><section class="stagebox" id="stagebox"></section><aside class="info" id="info"></aside></div>`;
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
  $('#qnav').innerHTML = S.x.rubric.questions.map(q => { const n = count(q, 'todo'); return `<button data-act="q" data-id="${esc(q.id)}" class="${q.id === Q ? 'on' : ''}" aria-label="${esc(qTitle(q))}，${n ? tr`还有 ${n} 份` : tr`已定完`}"><b>${esc(/^\d/.test(q.id) ? q.id : q.id.slice(0, lang === 'zh' ? 2 : 6))}</b><small>${n || '✓'}</small></button>`; }).join('');
}
function bar() {
  const q = question(), n = count(q, 'todo'), held = count(q, 'held'), done = count(q, 'done');
  return `<div class="bar"><h1>${esc(qTitle(q))}</h1><span class="left">${filter === 'todo' || mode === 'group' ? (n ? tr`还有 ${n} 份` : tr`定完了`) : `${tr`正在看：${FILTERS[filter]}`}<button class="link" data-act="filter" data-id="todo">${tr`返回`}</button>`}</span><span class="grow"></span>
    <span class="seg"><button data-act="mode" data-v="one" class="${mode === 'one' ? 'on' : ''}">${tr`一份份看`}</button><button data-act="mode" data-v="group" class="${mode === 'group' ? 'on' : ''}">${tr`一样的一起定`}</button></span>
    ${menu([...(mode === 'one' && list[at] ? [['whole', tr`看整张卷子`], ['draw', tr`重画批注圈`], ['history', tr`修改记录`]] : []), ...(held ? [['filter', tr`暂留的 ${held} 份`, 'data-id="held"']] : []), ...(done ? [['filter', tr`我改过的 ${done} 份`, 'data-id="done"']] : []), ['filter', tr`全部卷子`, 'data-id="all"'], ['keys', tr`快捷键`]])}</div>`;
}
/* ---------- 单份 ---------- */
function stage() {
  const pid = list[at], q = question(), box = $('#stagebox');
  if (!pid) {
    const next = S.x.rubric.questions.find(a => count(a, 'todo')), held = Object.values(S.x.cells).filter(c => c.source === 'held').length;
    box.innerHTML = `${bar()}<div class="ask"><span class="bigcheck">${icon('check')}</span><h1>${next ? tr`${esc(qTitle(q))}定完了` : held ? tr`只剩暂留的 ${held} 处` : tr`全部定完`}</h1>${next ? `<button class="primary huge" data-act="q" data-id="${esc(next.id)}">${tr`接着定${esc(qTitle(next))}`}</button>` : held ? `<button class="primary huge" data-act="heldNext">${tr`看暂留的`}</button>` : `<a class="btn primary huge" href="#/e/${S.id}/results">${tr`看成绩`}</a>`}</div>`;
    return;
  }
  const paper = S.x.papers.find(p => p.id === pid);
  box.innerHTML = `${bar()}<div class="stage ${drawing ? 'drawing' : ''}" id="stage"><div id="shotbox"><div id="ring"></div><img id="shot" alt="${tr`${esc(nameOf(paper) || pid)} ${esc(qTitle(q))}的作答`}" draggable="false" src="${cropUrl(pid, q.id, near ? '&near=true' : '')}"></div></div>
    <div class="zooms"><button data-act="zoom" data-z="-1" aria-label="${tr`缩小`}">−</button><button data-act="zoom" data-z="1" aria-label="${tr`放大`}">＋</button><button data-act="near" class="${near ? 'on' : ''}" aria-label="${tr`看周边`}" title="${tr`看周边（空格）`}">${icon('expand')}</button></div>${drawing ? `<div class="say float">${tr`拖一个框，圈住写错的地方`}</div>` : ''}
    <div class="score"><div class="who">${esc(nameOf(paper) || pid)}<small>${nameOf(paper) ? pid : ''}</small></div><div class="rows">${q.points.map((p, i) => line(pid, p, i)).join('')}</div></div>
    <div class="film" id="film">${list.map((id, i) => `<button data-act="go" data-i="${i}" class="${i === at ? 'on' : ''}" aria-label="${tr`第 ${i + 1} 份`}"><img loading="lazy" alt="" src="${closeup(id, q, cell(id, q.points[row]).mark)}">${badge(id, q)}</button>`).join('')}</div>`;
  const img = $('#shot');
  img.onload = fit;
  drag($('#stage'));
  ring();
  $('#film .on')?.scrollIntoView({ inline: 'center', block: 'nearest' });
  const rows = $('.rows'), now = $('.line.on', rows); // 小问多时，把正要定的那一行滚到眼前
  if (now) rows.scrollTop = now.offsetTop - rows.offsetTop - (rows.clientHeight - now.offsetHeight) / 2;
  const ahead = list[at + 1]; // 预取下一份，翻页不等图
  if (ahead) new Image().src = cropUrl(ahead, q.id);
}
function badge(pid, q) {
  const cs = q.points.map(p => cell(pid, p));
  if (cs.some(c => c.source === 'held')) return `<em class="held">${tr`留`}</em>`;
  if (cs.some(open)) return '<em class="todo"></em>';
  return `<em class="${cs.some(c => c.source === 'teacher') ? 'me' : 'ai'}">${fmt(cs.reduce((a, c) => a + c.score, 0))}</em>`;
}
const filled = c => Object.values(c.reads).some(r => r.fresh && r.model === '填涂识别'); // 程序读的填涂题，不是 AI 判的
// 两阅各投了几分，直接标在分数按钮下面
function votes(c, n) {
  const who = Object.entries(c.reads).filter(([, r]) => r.fresh && r.score === n).map(([k]) => READER[k]);
  return who.length ? `<small>${filled(c) ? tr`填涂` : who.length > 1 && !who.includes(READER.C) ? 'AI' : who.join(' ')}</small>` : '';
}
function line(pid, p, i) {
  const c = cell(pid, p), mine = c.source === 'teacher', tag = { held: tr`先放着的`, always: tr`这题每份都要你看`, conflict: tr`两遍不一样`, doubt: filled(c) ? tr`涂得不清楚` : tr`AI 拿不准`, uneven: tr`同样的答案给了不同的分`, missing: tr`AI 还没判`, stale: tr`标准改过，要重判` }[c.source] || '', one = question().points.length === 1;
  return `<div class="line ${i === row && !one ? 'on' : ''}" data-act="row" data-i="${i}">${one ? '' : `<b class="pt">${esc(pTitle(p))}</b>`}<div class="lv ${p.levels.length > 12 ? 'many' : ''}">${p.levels.map(n => `<button data-act="score" data-i="${i}" data-n="${n}" class="${mine && c.score === n ? 'me' : ''} ${!mine && c.suggest === n ? 'ai' : ''}">${fmt(n)}${mine ? '' : votes(c, n)}</button>`).join('')}</div>
    <span class="tag">${tag}</span><button class="link" data-act="${mine ? 'clear' : 'hold'}" data-i="${i}">${mine ? tr`撤回` : c.source === 'held' ? tr`取消暂留` : tr`先放着`}</button></div>`;
}
function info() {
  const q = question(), p = mode === 'group' ? S.byPoint[groupPoint] : q.points[row], pid = mode === 'one' ? list[at] : null, c = pid && cell(pid, p), fill = c && filled(c), reads = c ? Object.entries(c.reads).filter(([, r]) => r.fresh).slice(0, fill ? 1 : 3) : [];
  const texts = [...new Set(reads.map(([, r]) => r.text))];
  $('#info').innerHTML = `<section>${q.points.length > 1 ? `<small>${esc(pTitle(p))}</small>` : ''}${p.answer ? `<h2>${esc(p.answer)}</h2>` : ''}${p.criterion ? `<p>${esc(p.criterion)}</p>` : ''}</section>
    ${c && reads.length ? `<section class="reads">${texts.length === 1 && texts[0] ? `<p class="quote">“${esc(texts[0])}”</p>` : ''}${reads.map(([k, r]) => `<div class="read"><header title="${esc(r.model)}"><b>${fill ? tr`填涂` : READER[k]}</b>${r.score === null ? STATUS[r.status] : tr`${fmt(r.score)} 分`}</header>${texts.length > 1 ? `<p class="quote">“${esc(r.text || tr`空白`)}”</p>` : ''}<p>${esc(tr(r.doubt || r.reason))}</p></div>`).join('')}</section>` : ''}
    ${c && c.source === 'stale' ? `<section><p class="warn">${tr`标准改过了，AI 要重判这一处`}</p></section>` : ''}
    ${c?.mark?.by === 'teacher' ? `<button class="link" data-act="unring">${tr`批注圈改回 AI 的位置`}</button>` : ''}`;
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
  try { cell(pid, p).mark = (await api(url('/marks'), { body: { paper: pid, point: p.id, box } })).mark; drawing = false; if (list[at] === pid) draw(); toast(box ? tr`圈好了` : tr`已改回 AI 的位置`, 'good'); } catch (e) { fail(e); ring(); }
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
// 写得一字不差的跟着一起定：还没定的，和 AI 给了别的分的。同一种答案只用想一次，分也不会不一样
function twins(pid, q, p, score) {
  if (!['fill', 'open'].includes(q.type)) return [];
  const words = id => { const r = Object.values(cell(id, p).reads).filter(a => a.fresh && a.status === 'ok').map(a => norm(a.text)); return r.length > 1 && new Set(r).size === 1 ? r[0] : ''; };
  const mine = words(pid);
  return mine ? S.x.papers.map(a => a.id).filter(id => id !== pid && cell(id, p).source !== 'teacher' && cell(id, p).score !== score && words(id) === mine) : [];
}
async function give(i, action, score) {
  const pid = list[at], q = question();
  if (!pid) return;
  row = i;
  const same = action === 'score' ? twins(pid, q, q.points[i], score) : [];
  if (!await commit([pid, ...same].map(id => ({ pid: id, p: q.points[i], action, score })))) return;
  if (same.length) toast(tr`还有 ${same.length} 份写得一样，一起定了`, 'good', { label: tr`撤销`, run: back });
  if (action === 'clear') return draw();
  const test = TEST[filter === 'held' ? 'held' : 'todo'];
  const nextRow = filter === 'done' || filter === 'all' ? (i + 1 < q.points.length ? i + 1 : -1) : q.points.findIndex((p, j) => j > i && test(cell(pid, p)));
  if (nextRow >= 0) { row = nextRow; return draw(); }
  const more = list.findIndex((id, j) => j > at && (filter === 'done' || filter === 'all' || matches(id, q, filter)));
  if (more >= 0) { at = more; firstRow(); return draw(); }
  relist(); // 到头了：先回看跳过的，再自动接下一题
  if (filter === 'done' || filter === 'all') at = list.length - 1;
  const next = filter === 'todo' && !list.length && S.x.rubric.questions.find(a => count(a, 'todo'));
  if (next) { toast(tr`${qTitle(q)}定完了，接着定${qTitle(next)}`, 'good'); Q = next.id; zoom = 1; relist(); }
  draw();
}
function move(d) { if (list[at + d]) { at += d; zoom = 1; firstRow(); draw(); } }
async function back() {
  const last = undo.at(-1);
  if (!last) return toast(tr`没有可撤销的操作`);
  if (!await commit(last, false)) return;
  undo.pop();
  if (mode === 'one') {
    Q = S.byPoint[last[0].p.id].q.id;
    if (!matches(last[0].pid, question(), filter)) filter = 'all';
    relist(last[0].pid);
    row = question().points.findIndex(p => p.id === last[0].p.id);
  }
  draw(); toast(last.length > 1 ? tr`已撤销 ${last.length} 处` : tr`已撤销`);
}
const adopt = () => { const p = question().points[row], c = list[at] && cell(list[at], p); if (!c || c.source === 'teacher') return; c.suggest === null ? toast(tr`两阅不一致，没有统一建议，请看图给分`) : give(row, 'score', c.suggest); };
function digit(ch) { // 支持 1.5、12 这类多位分值：还有更长的可能时稍等一下
  clearTimeout(typing);
  typed += ch;
  const lv = question().points[row].levels.map(fmt), exact = lv.includes(typed), longer = lv.some(s => s !== typed && s.startsWith(typed));
  const done = () => { const n = +typed; typed = ''; give(row, 'score', n); };
  if (exact && !longer) done();
  else if (longer) typing = setTimeout(() => exact ? done() : typed = '', 650);
  else { toast(tr`没有 ${typed} 分这一档`); typed = ''; }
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
    const id = !r ? tr`还没判` : texts.length > 1 ? tr`两阅识读不同，请单独看` : r.status === 'blank' ? tr`空白` : texts[0] || tr`没有识读文字`;
    const g = map.get(id) || map.set(id, { id, text: r && texts.length < 2 && r.text ? r.text : id, mixed: !r || texts.length > 1, items: [] }).get(id);
    g.items.push({ pid: paper.id, c });
  }
  return [...map.values()].sort((a, b) => a.mixed - b.mixed || b.items.length - a.items.length);
}
function groups() {
  const q = question();
  if (!q.points.some(p => p.id === groupPoint)) groupPoint = (q.points.find(p => S.x.papers.some(a => open(cell(a.id, p)))) || q.points[0]).id;
  const p = S.byPoint[groupPoint];
  $('#stagebox').innerHTML = `${bar()}<div class="groups">${q.points.length > 1 ? `<span class="seg">${q.points.map(a => `<button data-act="gp" data-id="${esc(a.id)}" class="${a.id === groupPoint ? 'on' : ''}">${esc(pTitle(a))}</button>`).join('')}</span>` : ''}
    ${buckets(p).map((g, i) => {
    const free = g.items.filter(x => x.c.source !== 'teacher' && !skip.has(`${x.pid}/${p.id}`)), need = g.items.some(x => x.c.score === null);
    return `<section class="group"><header><h2>${esc(g.text)}</h2><span class="left">${tr`${g.items.length} 份${g.mixed ? tr`，要一份份看` : ''}`}</span><span class="grow"></span>${g.mixed ? '' : `<div class="lv">${p.levels.slice(0, 14).map(n => `<button data-act="bulk" data-g="${i}" data-n="${n}" ${free.length ? '' : 'disabled'} class="${free.length && free.every(x => x.c.suggest === n) ? 'ai' : ''}">${fmt(n)}${need && free.some(x => votes(x.c, n)) && !free.every(x => x.c.suggest === n) ? votes(free[0].c, n) : ''}</button>`).join('')}</div>`}</header>
      <div class="thumbs">${g.items.map(x => { const t = x.c.source === 'teacher', out = skip.has(`${x.pid}/${p.id}`); return `<button data-act="${g.mixed || t ? 'jump' : 'skip'}" data-id="${x.pid}" class="${out ? 'out' : ''}" title="${g.mixed || t ? tr`点开看这一份` : out ? tr`点一下放回来` : tr`点一下排除这一份`}"><img loading="lazy" alt="${x.pid}" src="${closeup(x.pid, q, x.c.mark)}">${t ? `<em class="me">${fmt(x.c.score)}</em>` : x.c.score === null ? '<em class="todo"></em>' : ''}${out ? `<i>${tr`不算它`}</i>` : ''}</button>`; }).join('')}</div></section>`;
  }).join('')}</div>`;
}
export const actions = {
  q(el) { Q = el.dataset.id; filter = count(question(), 'todo') ? 'todo' : 'all'; zoom = 1; relist(); draw(); $('#view').focus({ preventScroll: true }); },
  filter(el) { mode = 'one'; filter = el.dataset.id; relist(); draw(); },
  mode(el) { mode = el.dataset.v; skip.clear(); relist(); draw(); },
  heldNext() { const q = S.x.rubric.questions.find(a => count(a, 'held')); mode = 'one'; filter = 'held'; if (q) Q = q.id; relist(); draw(); },
  keys() { dialog(`<h2>${tr`快捷键`}</h2><div class="keys">${[['0–9', tr`给分`], ['↵', tr`听 AI 的`], ['Q W', tr`听一阅 / 二阅`], ['S', tr`先放着`], ['Z', tr`撤销`], ['← →', tr`换一份`], ['↑ ↓', tr`换小问`], [tr`空格`, tr`看周边`], ['C', tr`重画圈`]].map(([k, t]) => `<div><kbd>${k}</kbd>${t}</div>`).join('')}</div><footer><button class="primary" data-close>${tr`知道了`}</button></footer>`, 'small'); },
  go(el) { at = +el.dataset.i; zoom = 1; firstRow(); draw(); },
  row(el) { row = +el.dataset.i; $$('.line').forEach((l, i) => l.classList.toggle('on', i === row)); ring(); info(); },
  draw() { drawing = !drawing; stage(); },
  unring: () => saveMark(null),
  score: el => give(+el.dataset.i, 'score', +el.dataset.n),
  hold(el) { const i = +el.dataset.i; return give(i, cell(list[at], question().points[i]).source === 'held' ? 'clear' : 'hold'); },
  clear: el => give(+el.dataset.i, 'clear'),
  take(el) { const c = cell(list[at], question().points[row]), r = c.reads[el.dataset.k]; if (r?.fresh && r.score !== null && c.source !== 'teacher') return give(row, 'score', r.score); },
  zoom(el) { zoom = Math.min(6, Math.max(1, zoom * (el.dataset.z > 0 ? 1.35 : 1 / 1.35))); fit(); },
  near() { near = !near; stage(); },
  whole() {
    const paper = S.x.papers.find(p => p.id === list[at]), page = S.x.template.regions[Q]?.[0]?.page || 0;
    dialog(`<div class="head"><h2>${esc(nameOf(paper) || paper.id)}</h2><span class="seg"><button class="on" data-k="page">${tr`原卷`}</button><button data-k="marked">${tr`批注后`}</button></span><button data-close class="icon" aria-label="${tr`关闭`}">×</button></div><div class="pages one">${[page, ...paper.pages.map((_, i) => i).filter(i => i !== page)].map(i => `<img data-n="${i}" src="/api/exams/${S.id}/papers/${paper.id}/page/${i}.jpg?k=${paper.pages[i].key}" alt="${tr`第 ${i + 1} 页`}">`).join('')}</div>`, 'wide');
    $$('#dialog [data-k]').forEach(b => b.onclick = () => { $$('#dialog [data-k]').forEach(a => a.classList.toggle('on', a === b)); $$('#dialog img').forEach(m => m.src = `/api/exams/${S.id}/papers/${paper.id}/${b.dataset.k}/${m.dataset.n}.jpg?t=${Date.now()}`); });
  },
  async history() {
    const p = question().points[row], h = await api(url(`/history?paper=${list[at]}&point=${encodeURIComponent(p.id)}`)), time = s => s.slice(0, 16).replace('T', ' ');
    dialog(`<h2>${tr`${list[at]} · ${esc(pTitle(p))} 的修改记录`}</h2><div class="log">${h.decisions.map(d => `<p><time>${time(d.created)}</time><b class="me">${{ score: tr`定 ${fmt(d.score)} 分`, hold: tr`暂留`, clear: tr`撤回定分` }[d.action]}</b>${esc(d.note)}</p>`).join('') || `<p class="hint">${tr`你还没有改过这一处。`}</p>`}
      ${h.reads.map(r => `<p><time>${time(r.created)}</time><b class="ai">${READER[r.reader]} ${r.score === null ? STATUS[r.status] : fmt(r.score) + ` ${tr`分`}`}</b>${esc(tr(r.model))}</p>`).join('')}</div><footer><button data-close>${tr`关闭`}</button></footer>`, 'small');
  },
  gp(el) { groupPoint = el.dataset.id; skip.clear(); draw(); },
  skip(el) { const k = `${el.dataset.id}/${groupPoint}`; skip.has(k) ? skip.delete(k) : skip.add(k); groups(); },
  jump(el) { mode = 'one'; filter = 'all'; relist(el.dataset.id); row = question().points.findIndex(p => p.id === groupPoint); draw(); },
  bulk: el => busy(el, async () => {
    const p = S.byPoint[groupPoint], g = buckets(p)[el.dataset.g], n = +el.dataset.n;
    const items = g.items.filter(x => x.c.source !== 'teacher' && !skip.has(`${x.pid}/${p.id}`)).map(x => ({ pid: x.pid, p, action: 'score', score: n }));
    if (await commit(items)) { draw(); toast(tr`「${g.text.slice(0, 12)}」${items.length} 份都定为 ${fmt(n)} 分`, 'good', { label: tr`撤销`, run: back }); }
  }),
};
