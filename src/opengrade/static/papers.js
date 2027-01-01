// 卷子：放名单、放扫描件、对上人。能自动对上的自动对，只把拿不准的拿出来问。
import { $, $$, esc, api, toast, ask, pick, formOf, busy, dialog, fail, S, load, url, nameOf, icon, menu } from './core.js';
let only = false, shown = null, auto = null;
const redraw = async () => { await load(); render($('#view')); document.dispatchEvent(new Event('og:top')); document.dispatchEvent(new Event('og:dock')); };
const off = p => p.pages.some(g => !g.ok && !g.checked);
const unnamed = () => S.x.papers.filter(p => !p.student_id).length, bad = () => S.x.papers.filter(off).length;
export const next = () => {
  const x = S.x;
  if (!x.papers.length || x.job?.state === 'running') return null;
  if (bad()) return { label: `看看没对准的 ${bad()} 份`, run: () => actions.open({ dataset: { id: x.papers.find(off).id } }) };
  if (unnamed() && x.students.length) return { label: `给 ${unnamed()} 份卷子对上人`, run: () => match() };
  return { label: '下一步：让 AI 判', href: `#/e/${S.id}/grade` };
};
export function render(el) {
  const x = S.x, job = ['scan', 'identify'].includes(x.job?.kind) && x.job.state === 'running' ? x.job : null;
  if (!x.template.pages.length) { el.innerHTML = `<div class="ask"><h1>先放一张空白答题卡</h1><a class="btn primary huge" href="#/e/${S.id}/sheet">去放</a></div>`; return; }
  if (!x.papers.length) {
    el.innerHTML = `<div class="ask"><h1>${job ? '正在把每一页摆正' : '把卷子放进来'}</h1><div id="job">${jobBar(job)}</div>${job ? '' : `<div class="picks"><button data-act="roster" class="${x.students.length ? 'done' : ''}">${icon(x.students.length ? 'check' : 'people')}<b>${x.students.length ? `名单 ${x.students.length} 人` : '学生名单'}</b><span>${x.students.length ? '点开可以改' : '可以晚点再放'}</span></button>
      <button data-act="scan">${icon('stack')}<b>扫描件</b><span>PDF 或照片，一次全选</span></button></div>`}</div>`;
  } else {
    const list = x.papers.filter(p => !only || !p.student_id || off(p)), used = new Set(x.papers.map(p => p.student_id));
    el.innerHTML = `<div class="wrap"><div class="head"><h1>${x.papers.length} 份卷子</h1>${menu([['scan', '再放一些扫描件'], ['roster', x.students.length ? '改名单' : '放名单'], ...(x.students.length ? [['match', '重新核对姓名']] : []), ...(unnamed() || bad() ? [['only', only ? '显示全部' : '只看有问题的']] : [])])}</div>
      <div id="job">${jobBar(job)}</div>${x.students.length ? '' : `<button class="notebar" data-act="roster">${icon('people')}<span>放上名单，就能对上姓名</span></button>`}
      <datalist id="names">${x.students.filter(s => !used.has(s.id)).map(s => `<option value="${esc(s.name)}">${esc(s.id)} ${esc(s.class_name)}</option>`).join('')}</datalist><div class="strips">${list.map(card).join('')}</div></div>`;
  }
  if (x.job?.kind === 'identify' && x.job.result && shown !== x.job.id) { shown = x.job.id; setTimeout(() => found(x.job)); }
  if (auto === 'wait' && x.papers.length && !job) { auto = null; if (x.template.number?.kind === 'bubble' && x.students.length && unnamed()) setTimeout(() => identify('bubble')); } // 有填涂考号就直接对，不再问
  $$('[data-name]').forEach(i => i.onchange = () => assign(i.dataset.name, i.value.trim()).catch(e => { fail(e); i.value = nameOf(x.papers.find(p => p.id === i.dataset.name)); }));
}
function card(p) {
  const src = S.x.template.masks.length ? `crop.jpg?q=&name=true&w=560&k=${p.pages[0].key}` : `page/0.jpg?w=400&k=${p.pages[0].key}`;
  return `<article class="strip ${off(p) ? 'off' : ''}"><button data-act="open" data-id="${p.id}" aria-label="看 ${p.id} 整页"><img loading="lazy" alt="" src="/api/exams/${S.id}/papers/${p.id}/${src}">${off(p) ? '<em>没对准</em>' : ''}</button><div class="whois"><small>${p.id.slice(1)}</small><input data-name="${p.id}" list="names" value="${esc(nameOf(p))}" placeholder="${S.x.students.length ? '是谁？' : p.id}" ${S.x.students.length ? '' : 'disabled'} aria-label="${p.id} 的学生"></div></article>`;
}
async function assign(pid, text) {
  let sid = null;
  if (text) {
    const hits = S.x.students.filter(s => s.id === text || s.name === text);
    if (!hits.length) throw Error(`名单里没有「${text}」`);
    if (hits.length > 1) throw Error(`有 ${hits.length} 个「${text}」，请填学号：${hits.map(s => s.id).join('、')}`);
    sid = hits[0].id;
  }
  await api(url('/assign'), { body: { mapping: { [pid]: sid } } });
  const at = document.activeElement?.dataset?.name;
  await redraw();
  if (at) $(`[data-name="${at}"]`)?.focus();
}
const jobBar = j => j ? `<div class="progress"><i style="width:${j.total ? j.done / j.total * 100 : 0}%"></i></div><p class="center">${j.done} / ${j.total}　<button class="link" data-act="stop">停下</button></p>` : '';
export function onJob(j) { if ($('#job')) $('#job').innerHTML = jobBar(['scan', 'identify'].includes(j?.kind) && j.state === 'running' ? j : null); }

function rosterDialog(rows) {
  const d = dialog(`<h2>学生名单</h2><p>从 Excel 复制过来，粘贴就行</p><textarea id="rosterText" rows="12" spellcheck="false" placeholder="01&#9;张三&#9;九（1）班&#10;02&#9;李四&#9;九（1）班">${esc(rows.map(s => [s.id, s.name, s.class_name].join('\t')).join('\n'))}</textarea><footer><button class="link" id="rosterFile">选文件</button><span class="grow"></span><button data-close>取消</button><button class="primary" id="rosterSave">好了</button></footer>`, 'small');
  const parse = f => api('/roster/parse', { form: formOf([f], {}, 'file') }).then(r => r.students);
  $('#rosterFile').onclick = e => busy(e.target, async () => { const [f] = await pick('.xlsx,.csv,.txt'); if (f) rosterDialog(await parse(f)); });
  $('#rosterSave').onclick = e => busy(e.target, async () => { const text = $('#rosterText').value, students = text.trim() ? await parse(new File([text], 'roster.txt')) : []; await api(url('/students'), { method: 'PUT', body: { students } }); d.close(); await redraw(); toast(`名单共 ${students.length} 人`, 'good'); });
}
/* ---------- 对上人 ---------- */
const WAY = { bubble: 'bubble', number: 'digits', name: 'pen' };
async function match() {
  const left = unnamed(), [{ profiles }, ways] = await Promise.all([api('/settings'), api(url('/identifiers'))]), usable = profiles.filter(p => p.model);
  const list = [...(left ? [{ name: '@order', title: '按名单顺序', icon: 'order' }] : []), ...ways.map(w => ({ ...w, icon: WAY[w.name] || 'plug', missing: w.missing || (w.online && w.owner === '内置' && !usable.length ? '还没接 AI' : '') }))];
  const d = dialog(`<h2>怎么认出是谁的？</h2><div class="picks ways">${list.map(w => `<button data-w="${esc(w.name)}" ${w.missing ? 'disabled' : ''}>${icon(w.icon)}<b>${esc(w.title)}</b><span>${w.missing ? esc(w.missing) : w.online ? `${icon('cloud')}会联网` : `${icon('shield')}不联网`}</span></button>`).join('')}</div><p class="center">认出来后由你确认。也可以关掉这里，自己填</p>`, 'mid');
  $$('[data-w]', d).forEach(b => b.onclick = async () => {
    const w = list.find(x => x.name === b.dataset.w);
    d.close();
    if (w.name === '@order') return order();
    if (!w.online) return identify(w.name);
    const p = usable[0];
    if (w.owner !== '内置') { if (await ask('会联网', '这个插件会把学生信息发到网上。确认可以这样做吗？', '可以，开始')) identify(w.name); return; }
    const c = dialog(`<h2>${w.name === 'name' ? '姓名' : '考号'}图片会发出去</h2><p>名单不会发，只在本机比对。</p>${usable.length > 1 ? `<label>发给<select id="whom">${usable.map(u => `<option value="${u.id}">${esc(u.name)} · ${esc(u.base_url.split('/')[2])}</option>`).join('')}</select></label>` : `<p>发往 <b>${esc(p.base_url.split('/')[2])}</b></p>`}<footer><button data-close>不了</button><button class="primary" id="goOn">可以，开始</button></footer>`, 'small');
    $('#goOn').onclick = e => busy(e.target, async () => { const id = $('#whom')?.value || p.id; c.close(); await identify(w.name, id); });
  });
}
async function identify(method, profile_id = null) {
  try { await api(url('/identify'), { body: { method, profile_id, everyone: !unnamed() } }); await redraw(); document.dispatchEvent(new Event('og:watch')); } catch (e) { fail(e); }
}
async function order() {
  const used = new Set(S.x.papers.map(p => p.student_id)), free = S.x.students.filter(s => !used.has(s.id)), todo = S.x.papers.filter(p => !p.student_id), n = Math.min(free.length, todo.length);
  if (!n) return toast('名单里没有剩下的人了', 'bad');
  if (!await ask('按顺序对上？', `${n} 份卷子，从 ${free[0].name} 到 ${free[n - 1].name}。${free.length !== todo.length ? `\n\n卷子 ${todo.length} 份，学生 ${free.length} 人，数目不同。有人缺考就会错位。` : ''}`, '对上')) return;
  await api(url('/assign'), { body: { mapping: Object.fromEntries(todo.slice(0, n).map((p, i) => [p.id, free[i].id])) } });
  await redraw(); toast('对上了，请扫一眼姓名', 'good');
}
function found(job) { // 有把握的已勾好，拿不准的排最前
  const r = job.result, list = r.found.filter(f => !f.same).sort((a, b) => 'nms'.indexOf(a.level[0]) - 'nms'.indexOf(b.level[0])), t = S.x.template, b = t.masks[0] || t.number || { page: 0, x: 0, y: 0, w: 1, h: .2 };
  if (!list.length) return toast(r.found.length ? '全都对得上' : '一份也没认出来', r.found.length ? 'good' : 'bad');
  const now = pid => nameOf(S.x.papers.find(p => p.id === pid)), sure = list.filter(f => f.level === 'sure' && !now(f.paper)).length;
  const img = pid => { const g = S.x.papers.find(p => p.id === pid)?.pages[b.page]; return `/api/exams/${S.id}/papers/${pid}/area.jpg?page=${b.page}&x=${b.x}&y=${b.y}&w=${b.w}&h=${b.h}&k=${g?.key}`; };
  const d = dialog(`<h2>认出 ${sure} 份${list.length > sure ? `，${list.length - sure} 份要你看` : ''}</h2><div class="found">${list.map(f => { const ok = f.level === 'sure' && !now(f.paper); return `<label class="${ok ? '' : 'maybe'}"><input type="checkbox" data-p="${f.paper}" ${ok ? 'checked' : ''}><img loading="lazy" src="${img(f.paper)}" alt="${f.paper}"><span><select data-s="${f.paper}" aria-label="${f.paper} 的学生"><option value="">不知道是谁</option>${S.x.students.map(s => `<option value="${esc(s.id)}" ${s.id === f.student_id ? 'selected' : ''}>${esc(s.name)}　${esc(s.id)}</option>`).join('')}</select>${ok ? '' : `<small>${esc(f.note || '和现在的不一样')}${now(f.paper) ? `，现在是 ${esc(now(f.paper))}` : ''}</small>`}</span></label>`; }).join('')}</div>
    <footer><button data-close>先不用</button><button class="primary huge" id="foundOk"></button></footer>`, 'mid');
  const count = () => { const n = $$('[data-p]:checked', d).length; $('#foundOk').textContent = `对上 ${n} 份`; $('#foundOk').disabled = !n; };
  d.onchange = e => { const s = e.target.dataset.s; if (s) $(`[data-p="${s}"]`, d).checked = true; count(); };
  count();
  $('#foundOk').onclick = e => busy(e.target, async () => {
    await api(url('/assign'), { body: { mapping: Object.fromEntries($$('[data-p]:checked', d).map(c => [c.dataset.p, $(`[data-s="${c.dataset.p}"]`, d).value || null])) } });
    d.onchange = null; d.close(); await redraw();
  });
}
// 画出扫描件里页的先后：数字是第几份，白的是正面，灰的是反面
const pagesPic = s => `<span class="seqpic">${s.split(' ').map(c => `<i class="${c[1] === '反' ? 'b' : ''}">${c[0]}<small>${c[1]}</small></i>`).join('')}</span>`;
export const actions = {
  match, stop: () => api(url('/job'), { method: 'DELETE' }), only() { only = !only; render($('#view')); }, roster: () => rosterDialog(S.x.students),
  async scan() {
    const files = await pick('.pdf,image/*,.zip', true);
    if (!files.length) return;
    const go = async order => { auto = 'wait'; await api(url('/scans'), { form: formOf(files, { order }) }); await redraw(); document.dispatchEvent(new Event('og:watch')); };
    if (S.x.template.pages.length !== 2) return go('sequential');
    const d = dialog(`<h2>卷子是按什么顺序扫的？</h2><div class="picks three"><button data-o="sequential">${pagesPic('1正 1反 2正 2反')}<b>双面扫</b></button><button data-o="stacked">${pagesPic('1正 2正 1反 2反')}<b>先正面，再反面</b></button><button data-o="stacked-reverse">${pagesPic('1正 2正 2反 1反')}<b>整叠翻过来扫反面</b></button></div>`, 'mid');
    $$('[data-o]', d).forEach(b => b.onclick = () => busy(b, async () => { await go(b.dataset.o); d.close(); }));
  },
  open(el) {
    const p = S.x.papers.find(a => a.id === el.dataset.id);
    const d = dialog(`<div class="head"><h2>${esc(nameOf(p) || p.id)}</h2>${menu([...(p.pages.length === 2 ? [['', '正反面对调', 'id="pSwap"']] : []), ['', '删除这份', 'id="pDel"']])}</div>${off(p) ? '<p class="warn">这份没自动对准。题目的位置看着对吗？</p>' : ''}<div class="pages">${p.pages.map((g, i) => `<img src="/api/exams/${S.id}/papers/${p.id}/page/${i}.jpg?w=1100&k=${g.key}" alt="第 ${i + 1} 页">`).join('')}</div><footer><button data-close>${off(p) ? '再想想' : '关闭'}</button>${off(p) ? '<button class="primary huge" id="pOk">位置没问题</button>' : ''}</footer>`, 'wide');
    const act = (id, fn) => { const b = $('#' + id); if (b) b.onclick = () => busy(b, async () => { if (await fn() === false) return; d.close(); await redraw(); }); };
    act('pSwap', () => api(url(`/papers/${p.id}/swap`), { method: 'POST' }));
    act('pOk', () => api(url(`/papers/${p.id}/checked`), { method: 'POST' }));
    act('pDel', async () => { if (!await ask('删除这份卷子？', 'AI 判过的结果会一起删掉。', '删除', true)) return false; await api(url(`/papers/${p.id}`), { method: 'DELETE' }); });
  },
};
