import { $, $$, esc, fmt, api, toast, ask, busy, pick, formOf, dialog, download, S, load, url, TYPES } from './core.js';
let R, touched;
export const dirty = () => touched;
export async function leave() { return !touched || await ask('评分标准还没保存', '离开会丢掉刚才的修改。', '不保存，离开', true) ? (touched = false, true) : (history.back(), false); }

export function render(el, _, keep) {
  if (!keep || !touched) { R = structuredClone(S.x.rubric); touched = false; }
  draw(el);
}
const sum = () => R.questions.reduce((a, q) => a + q.points.reduce((b, p) => b + (+p.max || 0), 0), 0);
function draw(el = $('#view')) {
  const n = R.questions.reduce((a, q) => a + q.points.length, 0);
  el.innerHTML = `<div class="wrap narrow"><div class="head"><div><h1>评分标准</h1><p>${n ? `${R.questions.length} 道题，${n} 个评分点，满分 <b id="sum">${fmt(sum())}</b> 分` : '每个能单独给分的地方算一个评分点。写得越清楚，AI 判得越准。'}</p></div>
      <div class="row"><button data-act="import">导入表格</button><button data-act="draft">AI 起草</button><button class="primary" data-act="save" ${touched ? '' : 'disabled'}>保存</button></div></div>
    ${n ? `<label class="card pad block">全卷说明（可不填）<textarea data-top="instruction" rows="2" placeholder="例如：错别字不扣分；计算结果不带单位扣 1 分">${esc(R.instruction)}</textarea></label>`
      : `<div class="start3"><button data-act="import"><b>导入表格</b><span>Excel、CSV 或 JSON</span><a class="link" data-act="sample" href="#">下载模板</a></button>
         <button data-act="draft"><b>AI 起草</b><span>上传答案页，AI 整理成草稿，你来核对</span></button><button data-act="choice"><b>手动录入</b><span>先从选择题开始</span></button></div>`}
    ${R.questions.map(question).join('')}
    <div class="row center"><button data-act="choice">＋ 一组选择题</button><button data-act="addq">＋ 一道题</button>${S.x.rubric.questions.length ? '<button class="link" data-act="export">导出为表格</button>' : ''}</div></div>`;
  el.oninput = edit;
  el.onchange = e => { if (e.target.dataset.f === 'type') draw(); };
}
function question(q, i) {
  const choice = q.type === 'choice';
  return `<section class="card q" data-q="${i}"><div class="qh"><input data-f="id" value="${esc(q.id)}" aria-label="题号" class="w60">
      <select data-f="type" aria-label="题型">${Object.entries(TYPES).map(([k, v]) => `<option value="${k}" ${q.type === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
      <input data-f="title" value="${esc(q.title)}" placeholder="题目名称（可不填）" class="grow" aria-label="题目名称">
      <label class="check" title="即使两阅一致，也要老师看过才算定分"><input type="checkbox" data-f="review" ${q.review === 'always' ? 'checked' : ''}>每份都过目</label>
      <button class="icon" data-act="dropq" data-i="${i}" aria-label="删除这道题">×</button></div>
    ${choice ? '' : `<textarea data-f="stem" rows="1" placeholder="题干要点（可不填，写上能帮 AI 理解）">${esc(q.stem)}</textarea>`}
    <table class="pts ${choice ? 'choice' : ''}"><thead><tr><th>评分点</th><th>满分</th><th>可给的分</th><th>参考答案</th>${choice ? '' : '<th>判据：怎样给分</th>'}<th></th></tr></thead><tbody>
    ${q.points.map((p, j) => `<tr data-p="${j}"><td><input data-g="id" value="${esc(p.id)}"></td><td><input data-g="max" inputmode="decimal" value="${esc(p.max)}"></td>
      <td><input data-g="levels" value="${esc(Array.isArray(p.levels) ? p.levels.join(' / ') : p.levels ?? '')}" placeholder="0 / 1 / 2"></td><td><input data-g="answer" value="${esc(p.answer)}"></td>
      ${choice ? '' : `<td><textarea data-g="criterion" rows="1">${esc(p.criterion)}</textarea></td>`}<td><button class="icon" data-act="dropp" data-i="${i}" data-j="${j}" aria-label="删除这个评分点">×</button></td></tr>`).join('')}</tbody></table>
    <button class="link" data-act="addp" data-i="${i}">＋ 评分点</button></section>`;
}
function mark() { touched = true; const b = $('[data-act=save]'); if (b) b.disabled = false; }
function edit(e) {
  const t = e.target, q = R.questions[t.closest('[data-q]')?.dataset.q];
  if (t.dataset.top) R[t.dataset.top] = t.value;
  else if (t.dataset.f === 'review') q.review = t.checked ? 'always' : 'auto';
  else if (t.dataset.f) { q[t.dataset.f] = t.value; if (t.dataset.f === 'type') q.review = t.value === 'drawing' ? 'always' : 'auto'; }
  else if (t.dataset.g) {
    const p = q.points[t.closest('[data-p]').dataset.p];
    p[t.dataset.g] = t.value;
    if (t.dataset.g === 'max') { // 改满分后旧分档不再适用，留空按 1 分一档自动生成
      p.levels = ''; $('[data-g=levels]', t.closest('tr')).value = '';
      if ($('#sum')) $('#sum').textContent = fmt(sum());
    }
  }
  mark();
}
function adopt(rubric, from) { R = rubric; mark(); draw(); toast(`${from}，请核对后保存`, 'good'); }
const nextId = () => String(1 + Math.max(0, ...R.questions.flatMap(q => [q.id, ...q.points.map(p => p.id)]).map(s => parseInt(s) || 0)));
export const actions = {
  save: el => busy(el, async () => {
    const body = structuredClone(R);
    body.questions.forEach(q => q.points.forEach(p => { if (typeof p.levels === 'string') p.levels = p.levels.split(/[\s,，、/]+/).filter(Boolean); }));
    const judged = Object.values(S.x.cells).some(c => Object.keys(c.reads).length);
    await api(url('/rubric'), { method: 'PUT', body: { rev: S.x.rubric_rev, rubric: body } });
    touched = false; await load(); render($('#view'));
    document.dispatchEvent(new Event('og:top'));
    const stale = Object.values(S.x.cells).filter(c => c.source === 'stale').length;
    toast(judged && stale ? `已保存。${stale} 处判读因标准变化作废，请到「AI 阅卷」补判` : '已保存', 'good');
  }),
  async import() {
    const [f] = await pick('.xlsx,.csv,.json');
    if (f && (!R.questions.length || await ask('替换现在的评分标准？', '导入的内容会替换当前页面上的全部题目。保存之前不会生效。', '替换')))
      adopt((await api('/rubric/parse', { form: formOf([f], {}, 'file') })).rubric, '已导入');
  },
  sample(el, e) { e.stopPropagation(); return download('/rubric/sample.xlsx'); },
  export: () => download(url('/rubric.xlsx')),
  async draft() {
    const s = await api('/settings');
    if (!s.profiles.length) return toast('请先到「模型设置」添加模型', 'bad');
    const d = dialog(`<h2>让 AI 起草评分标准</h2><form><label>答案页（PDF 或图片）<input type="file" name="files" multiple accept=".pdf,image/*"></label><label>或粘贴文字<textarea name="text" rows="5"></textarea></label>
      <label>用哪个模型<select name="profile">${s.profiles.map(p => `<option value="${p.id}">${esc(p.name)} · ${esc(p.model)}</option>`).join('')}</select></label>
      <p class="hint">内容会发送给所选的模型服务。草稿可能有错，请逐条核对后再保存。</p><footer><button type="button" data-close>取消</button><button class="primary">开始起草</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); const f = new FormData(e.target);
      busy(e.submitter, async () => { const r = await api('/rubric/draft', { form: formOf(f.getAll('files').filter(x => x.size), { profile_id: f.get('profile'), text: f.get('text') }) }); d.close(); adopt(r.rubric, '草稿好了'); }); };
  },
  choice() {
    const d = dialog(`<h2>添加一组选择题</h2><form><label>这组的名称<input name="id" value="选择题" required></label><div class="cols2"><label>从第几题开始<input name="from" type="number" min="1" value="${nextId()}"></label><label>每题几分<input name="max" value="2" inputmode="decimal"></label></div>
      <label>答案<textarea name="answers" rows="2" required placeholder="单选直接连写：BCADB&#10;有多选就用空格隔开：B C ACD"></textarea></label><label>多选漏选得几分（可不填）<input name="partial" inputmode="decimal"></label><footer><button type="button" data-close>取消</button><button class="primary">添加</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)), raw = f.answers.trim().toUpperCase();
      const list = /[\s,，、]/.test(raw) ? raw.split(/[\s,，、]+/) : [...raw];
      if (!list.every(a => /^[A-Z]+$/.test(a))) return toast('答案只能写选项字母', 'bad');
      R.questions.push({ id: f.id, type: 'choice', title: '', stem: '', review: 'auto', points: list.map((a, i) => ({ id: String(+f.from + i), label: '', max: f.max, answer: a, criterion: '', levels: a.length > 1 && f.partial ? `0 / ${f.partial} / ${f.max}` : `0 / ${f.max}` })) });
      mark(); d.close(); draw(); };
  },
  addq() { const id = nextId(); R.questions.push({ id, type: 'open', title: '', stem: '', review: 'auto', points: [{ id, label: '', max: 2, levels: '', answer: '', criterion: '' }] }); mark(); draw(); $$('.q').at(-1).scrollIntoView({ block: 'center' }); },
  dropq(el) { R.questions.splice(el.dataset.i, 1); mark(); draw(); },
  addp(el) { const q = R.questions[el.dataset.i], last = q.points.at(-1); const m = last?.id.match(/^(.*?)(\d+)$/); if (q.points.length === 1 && last.id === q.id && q.type !== 'choice') last.id = `${q.id}.1`;
    q.points.push({ id: q.points.length === 1 && q.type !== 'choice' ? `${q.id}.2` : m ? m[1] + (+m[2] + 1) : `${q.id}.1`, label: '', max: last?.max ?? 2, levels: '', answer: '', criterion: '' }); mark(); draw(); },
  dropp(el) { const q = R.questions[el.dataset.i]; q.points.splice(el.dataset.j, 1); if (!q.points.length) R.questions.splice(el.dataset.i, 1); mark(); draw(); },
};
