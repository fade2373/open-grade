import { $, $$, esc, fmt, api, toast, ask, busy, dialog, download, S, load, url, qTitle, pTitle, icon, tr } from './core.js';
let D, sort = 'paper';

export async function render(el) {
  const x = S.x;
  if (!x.papers.length || !x.rubric.questions.length) { el.innerHTML = `<div class="ask"><h1>${tr`还没有成绩`}</h1><a class="btn primary huge" href="#/e/${S.id}/rubric">${tr`从头开始`}</a></div>`; return; }
  const [results, exporters] = await Promise.all([api(url('/results')), api('/exporters')]);
  D = results;
  const more = exporters.filter(m => !['scores.xlsx', 'scores.csv', 'marked.pdf', 'overlay.pdf', 'lesson.html'].includes(m.name)); // 共创者新加的导出自动出现
  const s = D.summary, final = x.snapshots.find(a => a.current), old = !final && x.snapshots[0];
  const rows = [...D.rows].sort((a, b) => sort === 'score' ? b.high - a.high || b.low - a.low : a.paper.localeCompare(b.paper));
  const todo = x.problems[0], where = todo?.includes('定分') ? ['review', tr`去定完`] : ['papers', tr`去处理`];
  el.innerHTML = `<div class="wrap results"><div class="verdict"><div>${todo ? `<h1>${esc(tr(todo))}</h1>` : final ? `<h1>${tr`${icon('check')}已定稿`}</h1><small>${tr`第 ${final.version} 版　${final.created.slice(0, 16).replace('T', ' ')}`}</small>` : `<h1>${old ? tr`第 ${old.version} 版之后改过分` : tr`全部定完了`}</h1>`}</div>
    <div class="downs"><button data-act="get" data-f="scores.xlsx">${tr`${icon('down')}成绩表`}</button><button data-act="get" data-f="scores.csv">${icon('table')}CSV</button><button data-act="print">${tr`${icon('print')}批注卷`}</button><button data-act="lesson">${tr`${icon('screen')}课堂讲评`}</button>${more.map(m => `<button data-act="get" data-f="${esc(m.name)}">${icon('down')}${esc(tr(m.title))}</button>`).join('')}${todo ? `<a class="btn primary huge" href="#/e/${S.id}/${where[0]}">${where[1]}</a>` : final ? '' : `<button class="primary huge" data-act="final">${old ? tr`重新定稿` : tr`定稿`}</button>`}</div></div>
    ${s.complete ? `<div class="nums">${[[tr`平均`, fmt(s.mean)], [tr`中位数`, fmt(s.median)], [tr`最高`, fmt(s.max)], [tr`最低`, fmt(s.min)], [tr`及格`, `${s.pass}<i>/${s.complete}</i>`], [tr`优秀`, `${s.excellent}<i>/${s.complete}</i>`]].map(([k, v]) => `<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>` : ''}
    <div class="two">${s.complete ? `<section><h2>${tr`分数分布`}</h2>${histogram()}</section>` : ''}<section><h2>${tr`哪里丢分多`}</h2><div class="rates">${[...D.points].filter(p => p.rate !== null).sort((a, b) => a.rate - b.rate).map(p => `<div class="rate" tabindex="0"><span>${esc(rateName(p))}</span><div class="track"><i style="width:${p.rate * 100}%"></i></div><b>${Math.round(p.rate * 100)}%</b>
        <div class="tip">${tr`满分 ${fmt(p.max)}${p.answer ? `　${tr`答案 ${esc(p.answer.slice(0, 30))}`}` : ''}`}<br>${tr`${p.full} 人满分，${p.zero} 人零分${p.pending ? tr`，${p.pending} 人未定` : ''}${p.wrong.length ? `<br>${tr`常写错成：${p.wrong.slice(0, 3).map(([t, n]) => `${esc(tr(t).slice(0, 18))} ×${n}`).join('、')}`}` : ''}`}</div></div>`).join('')}</div></section></div>
    <section class="scroll"><table class="grid"><thead><tr><th>${tr`姓名`}</th><th><button class="link" data-act="sort" data-id="${sort === 'score' ? 'paper' : 'score'}">${tr`总分${sort === 'score' ? ' ↓' : ''}`}</button></th><th>${tr`名次`}</th>${x.rubric.questions.map(q => `<th>${esc(/^\d/.test(q.id) ? q.id : q.id)}</th>`).join('')}</tr></thead><tbody>
      ${rows.map(r => `<tr><td>${esc(r.name || tr`没对上人`)} <small>${r.paper.slice(1)}</small></td><td><b>${r.pending ? `${fmt(r.low)}–${fmt(r.high)}` : fmt(r.low)}</b></td><td>${r.rank ?? '·'}</td>${x.rubric.questions.map(q => { const t = r.questions[q.id]; return `<td>${t.pending ? '·' : fmt(t.low)}</td>`; }).join('')}</tr>`).join('')}</tbody></table></section></div>`;
}
const rateName = p => { const q = S.x.rubric.questions.find(a => a.id === p.question); return q.points.length === 1 ? qTitle(q) : q.type === 'choice' ? tr`第 ${p.id} 题` : `${qTitle(q)} ${pTitle(p)}`; };
function histogram() {
  const done = D.rows.filter(r => !r.pending), full = D.summary.full;
  if (!done.length) return `<p class="hint">${tr`有试卷全部定分后才会显示。`}</p>`;
  const bins = Array.from({ length: 10 }, (_, i) => ({ from: i * 10, n: 0 }));
  done.forEach(r => bins[Math.min(9, Math.floor(r.low / full * 10))].n++);
  const top = Math.max(...bins.map(b => b.n));
  return `<div class="hist" role="img" aria-label="${tr`得分率分布，共 ${done.length} 份`}">${bins.map(b => `<div tabindex="0"><em>${b.n || ''}</em><i style="height:${b.n / top * 100}%"></i><small>${b.from}</small><div class="tip">${tr`得分率 ${b.from}%–${b.from + 10}%`}<br>${tr`${fmt(b.from / 100 * full)}–${fmt((b.from + 10) / 100 * full)} 分：${b.n} 人`}</div></div>`).join('')}</div><p class="hint center">${tr`得分率（%）`}</p>`;
}
async function grab(path) { // 有未定分时先问一句
  try { await download(path); } catch (e) {
    if (e.status !== 409) throw e;
    if (await ask(tr`还有没定分的`, tr`${e.message}。

仍要导出的话，没定的地方会印成“?”。`, tr`导出草稿`)) await download(path + (path.includes('?') ? '&' : '?') + 'draft=true');
  }
}
export const actions = {
  async lesson() { // 左边就是投屏会看到的样子
    const s = await api('/settings'), ai = s.profiles.filter(p => p.model), draft = S.x.problems.some(p => p.includes('定分'));
    const q = () => new URLSearchParams({ names: f.who.value === 'me', ink: f.ink.checked, ...(draft ? { draft: true } : {}) });
    const d = dialog(`<div class="printbox lessonbox"><iframe id="lv" title="${tr`讲评页预览`}" sandbox="allow-scripts"></iframe><form><div class="picks stackv"><label><input type="radio" name="who" value="class" checked>${icon('screen')}<b>${tr`给全班看`}</b><span>${tr`不出现姓名和名次`}</span></label><label><input type="radio" name="who" value="me">${icon('people')}<b>${tr`老师自己看`}</b><span>${tr`谁错了哪题、成绩单`}</span></label></div>
      <label class="check"><input type="checkbox" name="ink" checked>${tr`放上学生写的字`}</label>${ai.length ? `<button type="button" id="lw">${tr`${icon('spark')}让 AI 写讲法`}</button>` : ''}<footer><button type="button" data-close>${tr`取消`}</button><button class="primary huge">${tr`导出`}</button></footer></form></div>`, 'wide');
    const f = $('form', d), show = () => $('#lv').src = `/api/exams/${S.id}/export/lesson.html?${q()}&inline=true&t=${Date.now()}`;
    f.onchange = show; show();
    if (ai.length) $('#lw').onclick = e => busy(e.currentTarget, async () => { const p = ai.find(x => x.id === s.readers.A) || ai[0]; if (!$('#lw').dataset.ok) { $('#lw').dataset.ok = 1; $('#lw').lastChild.textContent = tr`只发汇总，不发姓名。发往 ${p.base_url.split('/')[2]}`; return; } $('#lw').lastChild.textContent = tr`正在写…`; await api(url('/lesson?profile_id=' + p.id), { method: 'POST' }); show(); $('#lw').lastChild.textContent = tr`写好了，再写一遍`; });
    f.onsubmit = e => { e.preventDefault(); busy(e.submitter, () => download(url(`/export/lesson.html?${q()}`))); };
  },
  get: el => busy(el, () => grab(url('/export/' + el.dataset.f))),
  sort(el) { sort = el.dataset.id; return render($('#view')); },
  final: el => busy(el, async () => {
    if (!await ask(tr`确认定稿？`, tr`会存下一份成绩快照。之后还可以改分，改了要重新定稿。`, tr`定稿`)) return;
    const { version } = await api(url('/finalize'), { method: 'POST' });
    await load(); await render($('#view')); document.dispatchEvent(new Event('og:top')); toast(tr`已定稿，第 ${version} 版`, 'good');
  }),
  print() {
    const old = JSON.parse(localStorage.getItem('og:print') || '{}'), two = S.x.template.pages.length > 1;
    const worst = [...D.rows].sort((a, b) => a.high - b.high)[0].paper;
    const field = (name, label) => `<label>${label}<input name="${name}" type="number" step="0.5" min="-50" max="50" value="${esc(old[name] ?? 0)}"></label>`;
    const d = dialog(`<div class="printbox"><img id="pv" alt="${tr`批注预览`}"><form><div class="picks stackv"><label><input type="radio" name="kind" value="marked.pdf" checked>${icon('page')}<b>${tr`画在卷子上`}</b><span>${tr`发电子版，或重新打印`}</span></label><label><input type="radio" name="kind" value="overlay.pdf">${icon('print')}<b>${tr`印回原卷`}</b><span>${tr`只有红字，套印在原来那张上`}</span></label></div>
        <label class="check"><input type="checkbox" name="ticks" ${old.ticks ? 'checked' : ''}>${tr`对的也打勾`}</label>
        <div id="ov" hidden><p>${tr`先导出一份试打。没对准就在这里挪几毫米。`}</p><div class="cols2">${field('dx', tr`${two ? tr`正面` : ''}右移`)}${field('dy', tr`${two ? tr`正面` : ''}下移`)}${two ? field('dx2', tr`反面右移`) + field('dy2', tr`反面下移`) : ''}</div><p>${tr`打印时选“实际大小 100%”`}</p></div>
        <footer><button data-close type="button">${tr`取消`}</button><button name="one" value="1">${tr`先试一份`}</button><button class="primary">${tr`导出全部`}</button></footer></form></div>`, 'wide');
    const f = $('form', d), sync = () => { $('#ov').hidden = f.kind.value !== 'overlay.pdf'; $('#pv').src = `/api/exams/${S.id}/papers/${worst}/marked/0.jpg?ticks=${f.ticks.checked}&overlay=${f.kind.value === 'overlay.pdf'}`; };
    f.onchange = sync; sync();
    f.onsubmit = e => { e.preventDefault();
      const v = Object.fromEntries(new FormData(f)), q = new URLSearchParams({ ticks: f.ticks.checked });
      if (v.kind === 'overlay.pdf') for (const k of ['dx', 'dy', 'dx2', 'dy2']) q.set(k, v[k] || 0);
      if (e.submitter.name === 'one') q.set('papers', worst);
      localStorage.setItem('og:print', JSON.stringify({ ...v, ticks: f.ticks.checked }));
      busy(e.submitter, () => grab(url(`/export/${v.kind}?${q}`))); };
  },
};
