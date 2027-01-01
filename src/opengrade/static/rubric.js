// 评分标准：选择题直接点字母，其他题一行一个得分点。一次只展开一道题。
import { $, $$, esc, fmt, api, toast, fail, ask, busy, pick, formOf, dialog, download, S, load, url, TYPES, icon, stepper, segmented, menu, redock } from './core.js';
let R, touched, open = -1;
const MODE = { whole: '整分', half: '半分', all: '全对才给', custom: '自定' };
export const dirty = () => touched;
export async function leave() {
  if (!touched) return true;
  try { await save(); return true; } catch (e) {
    if (await ask('有一处没填好', `${e.message}\n\n现在离开，刚才的修改不会保存。`, '不保存，离开', true)) { touched = false; return true; }
    history.back(); return false;
  }
}
export function render(el, _, keep) {
  if (!keep || !touched) { R = structuredClone(S.x.rubric); touched = false; open = -1; }
  draw(el);
}
export const next = () => R.questions.length ? { label: '下一步：画答题卡', note: `共 ${points()} 分`, run: async () => { if (touched) await save(); location.hash = `#/e/${S.id}/sheet`; } } : null;
const points = () => fmt(R.questions.reduce((a, q) => a + q.points.reduce((b, p) => b + (+p.max || 0), 0), 0));
const mark = () => { touched = true; redock(); };

function draw(el = $('#view')) {
  const n = R.questions.length;
  el.innerHTML = `<div class="wrap narrow">${n ? `<div class="head"><h1>评分标准</h1>${menu([['import', '导入表格'], ['draft', '让 AI 重新整理'], ['export', '导出表格'], ['note', '全卷说明']])}</div>
    ${R.instruction ? `<button class="notebar" data-act="note">${icon('note')}<span>${esc(R.instruction)}</span></button>` : ''}
    <div class="qs">${R.questions.map((q, i) => q.type === 'choice' ? choice(q, i) : i === open ? editor(q, i) : closed(q, i)).join('')}</div>${adders()}` : start()}</div>`;
  el.oninput = input;
  el.onkeydown = e => { if (e.key === 'Enter' && e.target.matches('[data-paste]')) { e.preventDefault(); actions.paste(e.target); } };
}
const start = () => `<div class="ask"><h1>先告诉 AI 怎么给分</h1><div class="picks three">
  <button data-act="draft">${icon('spark')}<b>上传答案</b><span>AI 帮你整理</span></button><button data-act="import">${icon('table')}<b>导入表格</b><span>Excel 或 CSV</span></button><button data-act="add" data-t="choice">${icon('pen')}<b>自己填</b><span>点一点就好</span></button></div>
  <button class="link" data-act="sample">下载表格模板</button></div>`;
const adders = () => `<div class="adders"><span>加一道</span>${[['choice', 'choice'], ['fill', 'fill'], ['open', 'lines'], ['drawing', 'draw']].map(([t, i]) => `<button data-act="add" data-t="${t}">${icon(i)}${TYPES[t]}</button>`).join('')}</div>`;

/* ---------- 选择题：就是一张答题卡 ---------- */
function choice(q, i) {
  const top = Math.max(4, ...q.points.flatMap(p => [...p.answer].map(c => c.charCodeAt(0) - 64)), q._n || 0), same = new Set(q.points.map(p => +p.max)).size === 1, multi = q.points.some(p => p.answer.length > 1);
  const part = q.points.find(p => p.levels?.length === 3)?.levels[1] ?? 0, full = same ? +q.points[0].max : 2;
  return `<section class="card qcard" data-q="${i}"><header><span class="badge">${icon('choice')}</span><h3>${esc(/^\d/.test(q.id) ? '选择题' : q.id)}</h3><span class="grow"></span>${q._each || !same ? '' : stepper('each', full, '每题', '分', i)}${multi ? stepper('part', part, '漏选', '分', i) : ''}${menu([['each', q._each || !same ? '每题分值一样' : '每题分值不同', `data-i="${i}"`], ['regroup', '改名或写题目内容', `data-i="${i}"`], ['watchq', q.review === 'always' ? '不用每份都看' : '每份我都看', `data-i="${i}"`], ['drop', '删除这组', `data-i="${i}"`]])}</header>
    <div class="omr ${q._each || !same ? 'wide' : ''}">${q.points.map((p, j) => `<div class="omrq"><b>${esc(p.id)}</b>${Array.from({ length: top }, (_, k) => String.fromCharCode(65 + k)).map(c => `<button data-act="letter" data-i="${i}" data-j="${j}" data-c="${c}" class="${p.answer.includes(c) ? 'on' : ''}" aria-pressed="${p.answer.includes(c)}">${c}</button>`).join('')}${q._each || !same ? stepper('one', p.max, '', '', i, j) : ''}</div>`).join('')}</div>
    <footer><input data-paste="${i}" placeholder="也可以一次粘贴：BCADB　多选用空格隔开" aria-label="粘贴答案" spellcheck="false"><span class="grow"></span>${stepper('count', q.points.length, '共', '题', i)}</footer></section>`;
}
/* ---------- 其他题 ---------- */
const typeIcon = { fill: 'fill', open: 'lines', drawing: 'draw' };
const qmax = q => fmt(q.points.reduce((a, p) => a + (+p.max || 0), 0));
function closed(q, i) {
  return `<section class="card qcard"><button class="fold" data-act="open" data-i="${i}"><span class="badge">${icon(typeIcon[q.type])}</span><h3>${esc(q.id)}${/^\d/.test(q.id) ? '.' : ''} ${esc(q.title || TYPES[q.type])}</h3><span class="peek">${q.points.map(p => `<i>${esc(p.answer || p.criterion || '未填')}<b>${fmt(p.max)}</b></i>`).join('')}</span><strong>${qmax(q)} 分</strong></button></section>`;
}
function modeOf(q) {
  if (q._mode === 'custom') return 'custom';
  const t = q.points.map(p => { const l = (p.levels || []).map(Number), m = +p.max; if (!l.length) return q._mode || 'whole'; if (l.length === 2 && m > 1) return 'all'; if (l.some(x => x % 1)) return l.length === m * 2 + 1 ? 'half' : ''; return l.length === m + 1 ? 'whole' : ''; });
  return t.every(x => x === t[0]) ? t[0] : t.includes('all') && q.points.every((p, i) => t[i] === 'all' || +p.max === 1) ? 'all' : 'custom';
}
function levels(max, mode) {
  max = +max || 1;
  if (mode === 'all') return [0, max];
  const s = mode === 'half' ? .5 : 1, out = Array.from({ length: Math.floor(max / s + 1e-9) + 1 }, (_, i) => i * s);
  return out.at(-1) === max ? out : [...out, max];
}
function editor(q, i) {
  return `<section class="card qcard open" data-q="${i}"><header><input class="qid" data-f="id" value="${esc(q.id)}" aria-label="题号"><input class="qtitle" data-f="title" value="${esc(q.title)}" placeholder="题目叫什么（可不填）" aria-label="题目名称">${segmented('type', { fill: '填空', open: '解答', drawing: '作图' }, q.type, i)}<button class="icon" data-act="drop" data-i="${i}" aria-label="删除">${icon('trash')}</button></header>
    <div class="pointrow"><textarea data-f="stem" rows="1" placeholder="题目内容，写上 AI 判得更准（可不填）" aria-label="题目内容">${esc(q.stem)}</textarea></div>
    ${q.points.map((p, j) => `<div class="pointrow" data-p="${j}">${q.points.length > 1 ? `<input class="plabel" data-g="label" value="${esc(p.label || `(${j + 1})`)}" aria-label="小问号">` : ''}<div class="two-in"><input data-g="answer" value="${esc(p.answer)}" placeholder="${q.type === 'drawing' ? '要画出什么' : '正确答案'}" aria-label="正确答案"><textarea data-g="criterion" rows="1" placeholder="怎样给分，例如：公式 1 分，结果 1 分" aria-label="怎样给分">${esc(p.criterion)}</textarea></div>${modeOf(q) === 'custom' ? `<input class="plevels" data-g="levels" value="${esc((p.levels || []).join(' / '))}" placeholder="0 / 1 / 3" aria-label="能给哪些分">` : stepper('max', p.max, '', '分', i, j)}<button class="icon ${q.points.length > 1 ? '' : 'ghosted'}" data-act="dropp" data-i="${i}" data-j="${j}" aria-label="删除这一条">×</button></div>`).join('')}
    <footer><button data-act="addp" data-i="${i}">＋ ${q.type === 'fill' ? '一空' : '一个得分点'}</button><span class="grow"></span>${segmented('mode', MODE, modeOf(q), i)}<label class="check"><input type="checkbox" data-f="review" ${q.review === 'always' ? 'checked' : ''}>每份我都看</label><button class="primary" data-act="open" data-i="-1">好了</button></footer></section>`;
}
function input(e) {
  const t = e.target, q = R.questions[t.closest('[data-q]')?.dataset.q];
  if (!q || t.dataset.paste !== undefined) return;
  if (t.dataset.f === 'review') q.review = t.checked ? 'always' : 'auto';
  else if (t.dataset.f === 'id') { const old = q.id; q.id = t.value.trim(); q.points.forEach(p => { if (p.id === old || p.id.startsWith(old + '.')) p.id = q.id + p.id.slice(old.length); }); }
  else if (t.dataset.f) q[t.dataset.f] = t.value;
  else if (t.dataset.g === 'levels') { const p = q.points[t.closest('[data-p]').dataset.p], l = t.value.split(/[\s/,，、]+/).filter(Boolean).map(Number); if (l.length > 1 && l.every(Number.isFinite)) { p.levels = [...new Set([0, ...l])].sort((a, b) => a - b); p.max = p.levels.at(-1); } }
  else if (t.dataset.g) q.points[t.closest('[data-p]').dataset.p][t.dataset.g] = t.value;
  mark();
}
const numbers = () => R.questions.flatMap(q => [q.id, ...q.points.map(p => p.id)]).map(s => parseInt(s) || 0);
const nextId = () => String(1 + Math.max(0, ...numbers()));
const blankChoice = id => ({ id: String(id), label: '', max: 2, levels: [0, 2], answer: '', criterion: '' });
async function save() {
  const body = structuredClone(R);
  for (const q of body.questions) {
    if (q.type === 'choice') { const miss = q.points.find(p => !p.answer); if (miss) throw Error(`第 ${miss.id} 题还没点答案`); }
    const bad = q.points.findIndex(p => !p.answer && !p.criterion);
    if (bad >= 0) { open = R.questions.findIndex(x => x.id === q.id); draw(); throw Error(`第 ${q.id} 题还没写答案`); }
  }
  const before = Object.values(S.x.cells).filter(c => c.source === 'stale').length;
  await api(url('/rubric'), { method: 'PUT', body: { rev: S.x.rubric_rev, rubric: body } });
  touched = false; await load(); R = structuredClone(S.x.rubric);
  document.dispatchEvent(new Event('og:top'));
  const stale = Object.values(S.x.cells).filter(c => c.source === 'stale').length;
  toast(stale > before ? `已保存，${stale} 处需要 AI 补判` : '已保存', 'good');
}
function adopt(r) { R = r; open = -1; mark(); draw(); toast('请过一遍再继续', 'good'); }
const redraw = () => { mark(); draw(); };
export const actions = {
  open(b) { open = +b.dataset.i; draw(); if (open >= 0) $('.qcard.open')?.scrollIntoView({ block: 'nearest' }); },
  letter(b) { const p = R.questions[b.dataset.i].points[b.dataset.j], s = new Set(p.answer); s.has(b.dataset.c) ? s.delete(b.dataset.c) : s.add(b.dataset.c); p.answer = [...s].sort().join(''); actions.fitChoice(R.questions[b.dataset.i]); redraw(); },
  fitChoice(q) { const part = q._part ?? q.points.find(p => p.levels?.length === 3)?.levels[1] ?? 0; q.points.forEach(p => p.levels = p.answer.length > 1 && part > 0 && part < p.max ? [0, part, +p.max] : [0, +p.max]); },
  paste(t) {
    const q = R.questions[t.dataset.paste], raw = t.value.trim().toUpperCase(), list = /[\s,，、]/.test(raw) ? raw.split(/[\s,，、]+/) : [...raw];
    if (!list.length || !list.every(a => /^[A-Z]+$/.test(a))) return toast('只能填选项字母', 'bad');
    const from = parseInt(q.points[0].id) || 1, max = q.points[0].max;
    q.points = list.map((a, k) => ({ ...(q.points[k] || blankChoice(from + k)), max, answer: [...new Set(a)].sort().join('') })); actions.fitChoice(q); redraw();
  },
  step(b) { // 所有加减都走这里
    const { k, i, j, d } = b.dataset, q = R.questions[i], by = +d;
    if (k === 'each') { const m = Math.max(1, +q.points[0].max + by); q.points.forEach(p => p.max = m); actions.fitChoice(q); }
    if (k === 'one') { q.points[j].max = Math.max(1, +q.points[j].max + by); actions.fitChoice(q); }
    if (k === 'part') { q._part = Math.min(q.points[0].max - 1, Math.max(0, (q._part ?? q.points.find(p => p.levels?.length === 3)?.levels[1] ?? 0) + by)); actions.fitChoice(q); }
    if (k === 'count') { if (by < 0 && q.points.length > 1) q.points.pop(); else if (by > 0) { const last = q.points.at(-1); q.points.push({ ...blankChoice((parseInt(last.id) || q.points.length) + 1), max: last.max, levels: [0, +last.max] }); } }
    if (k === 'max') { const p = q.points[j], mode = modeOf(q), s = mode === 'half' ? .5 : 1; p.max = Math.max(s, +p.max + by * s); p.levels = levels(p.max, mode); }
    redraw();
  },
  seg(b) { const { k, i, v } = b.dataset, q = R.questions[i]; if (k === 'type') { q.type = v; q.review = v === 'drawing' ? 'always' : 'auto'; } else { q._mode = v; if (v !== 'custom') q.points.forEach(p => p.levels = levels(p.max, v)); } redraw(); },
  add(b) {
    const t = b.dataset.t, n = nextId();
    if (t === 'choice') { const id = R.questions.some(q => q.id === '选择题') ? `选择题${R.questions.length + 1}` : '选择题'; R.questions.push({ id, type: t, title: '', stem: '', review: 'auto', points: Array.from({ length: 10 }, (_, k) => blankChoice(+n + k)) }); open = -1; }
    else { R.questions.push({ id: n, type: t, title: '', stem: '', review: t === 'drawing' ? 'always' : 'auto', points: [{ id: n, label: '', max: 2, levels: t === 'fill' ? [0, 2] : [0, 1, 2], answer: '', criterion: '' }] }); open = R.questions.length - 1; }
    redraw(); const last = $$('.qcard').at(-1); last.scrollIntoView({ block: 'center', behavior: 'smooth' }); if (t !== 'choice') $('[data-g=answer]', last).focus();
  },
  addp(b) { const q = R.questions[b.dataset.i], last = q.points.at(-1); if (q.points.length === 1 && last.id === q.id) last.id = q.id + '.1'; let n = q.points.length + 1; while (numbersHas(`${q.id}.${n}`)) n++; q.points.push({ id: `${q.id}.${n}`, label: `(${n})`, max: last.max, levels: [...last.levels], answer: '', criterion: '' }); if (!q.points[0].label) q.points[0].label = '(1)'; redraw(); $$('.qcard.open [data-g=answer]').at(-1).focus(); },
  dropp(b) { const q = R.questions[b.dataset.i]; if (q.points.length > 1) { q.points.splice(b.dataset.j, 1); redraw(); } },
  drop(b) { const [q] = R.questions.splice(b.dataset.i, 1), at = +b.dataset.i; open = -1; redraw(); toast(`删掉了${q.id}`, '', { label: '撤销', run: () => { R.questions.splice(at, 0, q); redraw(); } }); },
  each(b) { const q = R.questions[b.dataset.i], same = new Set(q.points.map(p => +p.max)).size === 1; if (q._each || !same) { q._each = false; q.points.forEach(p => p.max = q.points[0].max); actions.fitChoice(q); } else q._each = true; redraw(); },
  watchq(b) { const q = R.questions[b.dataset.i]; q.review = q.review === 'always' ? 'auto' : 'always'; redraw(); toast(q.review === 'always' ? '这组每份都会给你看' : '两遍一致就不打扰你', 'good'); },
  regroup(b) {
    const q = R.questions[b.dataset.i], d = dialog(`<form><h2>这组选择题</h2><label>名称<input name="id" required maxlength="20" value="${esc(q.id)}"></label><label>题目内容<textarea name="stem" rows="3" placeholder="可不填">${esc(q.stem)}</textarea></label><footer><button type="button" data-close>取消</button><button class="primary">好了</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); const f = e.target.elements; q.id = f.id.value.trim(); q.stem = f.stem.value.trim(); d.close(); redraw(); };
  },
  note() {
    const d = dialog(`<h2>全卷说明</h2><form><textarea name="t" rows="4" placeholder="例如：错别字不扣分">${esc(R.instruction)}</textarea><footer><button type="button" data-close>取消</button><button class="primary">好了</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); R.instruction = e.target.t.value.trim(); d.close(); redraw(); };
  },
  async import() { const [f] = await pick('.xlsx,.csv,.json'); if (f && (!R.questions.length || await ask('换成表格里的内容？', '现在的题目会被替换。', '替换'))) adopt((await api('/rubric/parse', { form: formOf([f], {}, 'file') })).rubric); },
  sample: () => download('/rubric/sample.xlsx'),
  export: async () => { if (touched) await save(); return download(url('/rubric.xlsx')); },
  async draft() {
    const s = await api('/settings'), list = s.profiles.filter(p => p.model);
    if (!list.length) { const go = await ask('要先接一个 AI', '接好以后回到这里，就能上传答案了。', '去接 AI'); if (go) location.hash = '#/settings/models'; return; }
    let files = [];
    const d = dialog(`<form><h2>把答案给 AI</h2><button type="button" class="dropzone small" id="dPick">${icon('page')}<b>选文件</b><span>PDF 或照片</span></button><textarea name="text" rows="3" placeholder="也可以把答案文字粘贴在这里"></textarea>
      <label>发给<select name="p">${list.map(p => `<option value="${p.id}" ${p.id === s.readers.A ? 'selected' : ''}>${esc(p.name)} · ${esc(p.base_url.split('/')[2])}</option>`).join('')}</select></label><footer><button type="button" data-close>取消</button><button class="primary huge">整理</button></footer></form>`, 'small');
    $('#dPick').onclick = async () => { const got = await pick('.pdf,image/*', true); if (got.length) { files = got; $('#dPick b').textContent = got.length > 1 ? `${got.length} 个文件` : got[0].name; } };
    $('form', d).onsubmit = async e => {
      e.preventDefault(); const f = e.target.elements, text = f.text.value, profile_id = f.p.value;
      if (!files.length && !text.trim()) return toast('先选文件，或粘贴文字', 'bad');
      const w = dialog('<div class="waiting"><span class="spin"></span><h2>正在看答案…</h2><p>一般要一两分钟</p></div>', 'small');
      try { const r = await api('/rubric/draft', { form: formOf(files, { profile_id, text }) }); w.close(); adopt(r.rubric); } catch (x) { w.close(); fail(x); }
    };
  },
};
const numbersHas = id => R.questions.some(q => q.points.some(p => p.id === id));
