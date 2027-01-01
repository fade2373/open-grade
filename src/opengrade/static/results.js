import { $, esc, fmt, api, toast, ask, busy, dialog, download, S, load, url, qTitle, pTitle, TYPES } from './core.js';
let D, sort = 'paper';

export async function render(el) {
  const x = S.x;
  if (!x.papers.length || !x.rubric.questions.length) { el.innerHTML = '<div class="empty"><h2>还没有成绩</h2><p>导入试卷并阅卷后，这里会出现成绩和分析。</p></div>'; return; }
  const [results, exporters] = await Promise.all([api(url('/results')), api('/exporters')]);
  D = results;
  const more = exporters.filter(m => !['scores.xlsx', 'scores.csv', 'marked.pdf', 'overlay.pdf'].includes(m.name)); // 共创者新加的导出自动出现
  const s = D.summary, final = x.snapshots.find(a => a.current), old = !final && x.snapshots[0];
  const rows = [...D.rows].sort((a, b) => sort === 'score' ? b.high - a.high || b.low - a.low : a.paper.localeCompare(b.paper));
  el.innerHTML = `<div class="wrap"><div class="head"><div><h1>成绩</h1><p>${final ? `<b class="good">已定稿，第 ${final.version} 版</b> · ${final.created.slice(0, 16).replace('T', ' ')}` : old ? `<b class="warn">第 ${old.version} 版定稿之后又有改动，需要重新定稿</b>` : '草稿，还没有定稿'}</p></div>
      <div class="row"><button data-act="get" data-f="scores.xlsx">导出 Excel</button><button data-act="print">批注卷和套印</button>${more.map(m => `<button data-act="get" data-f="${esc(m.name)}">${esc(m.title)}</button>`).join('')}${final ? '' : `<button class="primary" data-act="final" ${x.problems.length ? 'disabled' : ''}>定稿</button>`}</div></div>
    ${x.problems.length ? `<div class="card pad warnbox"><b>定稿前还要处理：</b>${x.problems.map(esc).join('；')}。<a href="#/e/${S.id}/${x.problems[0].includes('定分') ? 'review' : 'papers'}">去处理</a></div>` : ''}
    <div class="kpis"><div><small>平均分</small><b>${fmt(s.mean)}</b><span>满分 ${fmt(s.full)}</span></div><div><small>中位数</small><b>${fmt(s.median)}</b></div><div><small>最高 / 最低</small><b>${fmt(s.max)}<i> / ${fmt(s.min)}</i></b></div>
      <div><small>及格（60%）</small><b>${s.complete ? s.pass : "—"}</b>${s.complete ? "<span>人</span>" : ""}</div><div><small>优秀（85%）</small><b>${s.complete ? s.excellent : "—"}</b>${s.complete ? "<span>人</span>" : ""}</div></div>
    ${s.complete < s.papers ? `<p class="hint">以上只统计已全部定分的 ${s.complete} 份，另有 ${s.papers - s.complete} 份未定。</p>` : ''}
    <div class="two"><section class="card pad"><h2>分数分布</h2>${histogram()}</section>
      <section class="card pad"><h2>各评分点得分率</h2><div class="rates">${D.points.map(p => `<div class="rate" tabindex="0"><span>${esc(rateName(p))}</span><div class="bar ai"><i style="width:${(p.rate ?? 0) * 100}%"></i></div><b>${p.rate === null ? '—' : Math.round(p.rate * 100) + '%'}</b>
        <div class="tip"><b>${esc(rateName(p))}</b> · ${TYPES[p.type]} · ${fmt(p.max)} 分<br>满分 ${p.full} 人，零分 ${p.zero} 人${p.pending ? `，${p.pending} 人未定` : ''}${p.answer ? `<br>答案：${esc(p.answer)}` : ''}${p.wrong.length ? `<br>常见失分：${p.wrong.slice(0, 3).map(([t, n]) => `${esc(t.slice(0, 18))} ×${n}`).join('、')}` : ''}</div></div>`).join('')}</div></section></div>
    <section class="card tablebox"><div class="bar2 pad0"><h2>成绩表</h2><span class="grow"></span><div class="tabs">${[['paper', '按试卷'], ['score', '按分数']].map(([k, n]) => `<button data-act="sort" data-id="${k}" class="${k === sort ? 'on' : ''}">${n}</button>`).join('')}</div></div>
      <div class="scroll"><table class="grid"><thead><tr><th>试卷</th><th>姓名</th><th>总分</th><th>名次</th>${x.rubric.questions.map(q => `<th>${esc(qTitle(q))}</th>`).join('')}</tr></thead><tbody>
      ${rows.map(r => `<tr><td>${r.paper}</td><td>${esc(r.name) || '<span class="warn">未对上</span>'}</td><td><b>${r.pending ? `${fmt(r.low)}–${fmt(r.high)}` : fmt(r.low)}</b></td><td>${r.rank ?? '—'}</td>${x.rubric.questions.map(q => { const t = r.questions[q.id]; return `<td class="${t.pending ? 'pend' : ''}">${t.pending ? '待定' : fmt(t.low)}</td>`; }).join('')}</tr>`).join('')}</tbody></table></div></section></div>`;
}
const rateName = p => { const q = S.x.rubric.questions.find(a => a.id === p.question); return q.points.length === 1 ? qTitle(q) : q.type === 'choice' ? `第 ${p.id} 题` : `${qTitle(q)} ${pTitle(p)}`; };
function histogram() {
  const done = D.rows.filter(r => !r.pending), full = D.summary.full;
  if (!done.length) return '<p class="hint">有试卷全部定分后才会显示。</p>';
  const bins = Array.from({ length: 10 }, (_, i) => ({ from: i * 10, n: 0 }));
  done.forEach(r => bins[Math.min(9, Math.floor(r.low / full * 10))].n++);
  const top = Math.max(...bins.map(b => b.n));
  return `<div class="hist" role="img" aria-label="得分率分布，共 ${done.length} 份">${bins.map(b => `<div tabindex="0"><em>${b.n || ''}</em><i style="height:${b.n / top * 100}%"></i><small>${b.from}</small><div class="tip">得分率 ${b.from}%–${b.from + 10}%<br>${fmt(b.from / 100 * full)}–${fmt((b.from + 10) / 100 * full)} 分：${b.n} 人</div></div>`).join('')}</div><p class="hint center">得分率（%）</p>`;
}
async function grab(path) { // 有未定分时先问一句
  try { await download(path); } catch (e) {
    if (e.status !== 409) throw e;
    if (await ask('还有没定分的', `${e.message}。\n\n仍要导出的话，没定的地方会印成“?”。`, '导出草稿')) await download(path + (path.includes('?') ? '&' : '?') + 'draft=true');
  }
}
export const actions = {
  get: el => busy(el, () => grab(url('/export/' + el.dataset.f))),
  sort(el) { sort = el.dataset.id; return render($('#view')); },
  final: el => busy(el, async () => {
    if (!await ask('确认定稿？', '会存下一份成绩快照。之后还可以改分，改了要重新定稿。', '定稿')) return;
    const { version } = await api(url('/finalize'), { method: 'POST' });
    await load(); await render($('#view')); document.dispatchEvent(new Event('og:top')); toast(`已定稿，第 ${version} 版`, 'good');
  }),
  print() {
    const old = JSON.parse(localStorage.getItem('og:print') || '{}'), two = S.x.template.pages.length > 1;
    const worst = [...D.rows].sort((a, b) => a.high - b.high)[0].paper;
    const field = (name, label) => `<label>${label}<input name="${name}" type="number" step="0.5" min="-50" max="50" value="${esc(old[name] ?? 0)}"></label>`;
    const d = dialog(`<div class="head2"><h2>批注卷和套印</h2><button data-close class="icon" aria-label="关闭">×</button></div><div class="printbox"><figure><img id="pv" alt="批注预览"><figcaption>${worst} 的预览</figcaption></figure>
      <form><div><label class="opt"><input type="radio" name="kind" value="marked.pdf" checked><span><b>批注卷</b>红笔批注画在学生答卷上，适合发电子版或重新打印</span></label>
        <label class="opt"><input type="radio" name="kind" value="overlay.pdf"><span><b>套印</b>只有红字。把原卷放回打印机，批注直接印在原卷上</span></label></div>
        <label class="check"><input type="checkbox" name="ticks" ${old.ticks ? 'checked' : ''}>对的地方也打勾</label>
        <div id="ov" hidden><ol class="hint"><li>先用白纸试打一份，选“实际大小 100%”，关掉“适应页面”。</li><li>和原卷叠起来对着光看，量出偏了几毫米填在下面，再试一次。</li><li>对准后再放真卷子，顺序要和试卷编号一致。</li></ol>
          <div class="cols2">${field('dx', `${two ? '正面' : ''}向右移（毫米）`)}${field('dy', `${two ? '正面' : ''}向下移（毫米）`)}${two ? field('dx2', '反面向右移（毫米）') + field('dy2', '反面向下移（毫米）') : ''}</div></div>
        <p class="hint">圈的位置由 AI 找，再贴合到学生笔迹上。个别圈得不对，可以在复核台按 C 重画。</p>
        <footer><button name="one" value="1">只导出 1 份试试</button><button class="primary">导出全部</button></footer></form></div>`, 'wide');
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
