// AI 判卷：左边说现在怎样、下一步做什么，右边是全班每一格的真实进度。
import { $, $$, esc, api, toast, ask, pick, busy, dialog, download, S, load, url, nameOf, qTitle, pTitle, READER, icon, menu, tr, lang, compact } from './core.js';
let settings, counts, weak = [], grid = {}, tick = 0;
const KIND = { a: tr`AI 有把握`, w: tr`等你定`, t: tr`你定过`, u: tr`还没判` };

export async function render(el) {
  const x = S.x;
  if (!x.papers.length || !x.rubric.questions.length) {
    const to = x.rubric.questions.length ? ['papers', tr`去放卷子`] : ['rubric', tr`去填标准`];
    el.innerHTML = `<div class="ask"><h1>${tr`还差一步`}</h1><a class="btn primary huge" href="#/e/${S.id}/${to[0]}">${to[1]}</a></div>`;
    return;
  }
  [settings, counts, grid] = await Promise.all([api('/settings'), api(url('/runs/plan'), { body: { readers: ['A', 'B', 'C'] } }), api(url('/progress'))]);
  const two = x.info.reads === 2;
  weak = Object.values(grid).some(s => /[aw]/.test(s)) ? (await api(url('/quality'))).questions.filter(q => q.weak) : [];
  const first = two ? ['A', 'B'] : ['A'], n = counts.calls, calls = first.reduce((a, r) => a + n[r], 0), todo = calls + counts.unread;
  const job = x.job?.kind === 'grade' ? x.job : null, run = job?.state === 'running';
  const isDemo = x.demo && !Object.values(settings.readers).some(Boolean);
  const model = r => isDemo ? { name: tr`演示结果` } : settings.profiles.find(p => p.id === settings.readers[r] && p.model) || settings.judges.find(j => j.id === settings.readers[r]);
  const more = counts.third && !todo && n.C, team = first.join('') + (counts.third ? 'C' : ''), ready = counts.only_bubbles || first.every(model), blank = counts.no_region.length, none = Object.values(grid).every(s => /^u*$/.test(s)), wait = tally().w;
  const third = () => counts.third ? model('C') || { name: tr`两家再各看一眼` } : settings.readers.C === 'none' ? { name: tr`不用` } : null;
  const hosts = [...new Set(first.map(model).filter(m => m?.base_url).map(m => m.base_url.split('/')[2]))];
  const say = run ? tr`正在判` : blank ? tr`还有 ${blank} 题没圈` : !ready ? tr`还没接上 AI` : none ? (two ? `${tr`两遍独立判，`}<br>${tr`谈不拢的才找你`}` : `${tr`判一遍，`}<br>${tr`拿不准的找你`}`) : todo ? tr`还没判完` : wait ? `${tr`判完了，`}<br>${tr`${wait} 处等你定`}` : tr`全都定好了`;
  const main = blank ? `<a class="btn primary huge" href="#/e/${S.id}/sheet">${tr`去圈题`}</a>` : !ready ? `<a class="btn primary huge" href="#/settings/${settings.profiles.length ? 'flow' : 'models'}">${tr`接上 AI`}</a>`
    : run ? `<button class="huge" data-act="stop">${tr`停一下`}</button>` : todo ? `<button class="primary huge" data-act="run" data-r="${team}">${none ? tr`开始判` : tr`接着判`}</button>`
      : wait ? `<a class="btn primary huge" href="#/e/${S.id}/review">${tr`去定`}</a>` : `<a class="btn primary huge" href="#/e/${S.id}/results">${tr`看成绩`}</a>`;
  const side = run || blank || !ready ? '' : none && x.papers.length > 5 ? `<button class="huge" data-act="run" data-r="${team}" data-sample="5">${tr`先试 5 份`}</button>` : more ? `<button class="huge" data-act="run" data-r="C">${tr`让 AI 再看一遍`}</button>` : '';
  const reader = r => { const m = r === 'C' ? third() : model(r); return `<a class="reader" href="#/settings/flow" title="${tr`换一个`}"><b>${READER[r]}</b><span>${m ? esc(m.name) : r === 'C' && ready ? tr`再接一家 AI 才能用` : tr`选一个 AI`}</span><em id="r${r}">${m && !n[r] && (r !== 'C' || !todo) ? '✓' : ''}</em></a>`; };
  el.innerHTML = `<div class="judge"><div class="lead"><h1>${say}</h1><div class="readers">${counts.only_bubbles ? '' : [...first, ...(two && !isDemo ? ['C'] : [])].map(reader).join('')}</div><div class="cta">${main}${side}</div><div id="job">${jobBar(job)}</div>
      ${hosts.length && calls && !run ? `<p class="fine">${icon('shield')}<span>${tr`${x.template.masks.length ? tr`姓名已遮住` : `<b class="warn">${tr`没圈姓名区，姓名可能会发出去`}</b>`}，共 ${calls} 次请求，发往 ${esc(hosts.join('、'))}`}</span></p>` : ''}${counts.bubbles && !run ? `<p class="fine">${icon('choice')}<span>${tr`${counts.bubbles} 道填涂题由程序直接读，不用 AI`}</span></p>` : ''}</div>
    <div class="board"><div class="legend" id="legend">${legend()}</div><div class="cells" id="cells" style="--cols:${S.points.length}">${cellsHtml()}</div>${weak.length && !run ? `<div class="weak"><p>${tr`这几道题 AI 判得不稳，建议你来判`}</p>${weak.map(q => `<button data-act="take" data-id="${esc(q.id)}"><b>${esc(qTitle(x.rubric.questions.find(a => a.id === q.id)))}</b><small>${q.changed ? tr`你看过 ${q.seen} 处，改了 ${q.changed} 处` : tr`${q.n} 处里有 ${q.split} 处谈不拢`}</small></button>`).join('')}</div>` : ''}</div>
    <div class="corner">${menu([...first, ...(two ? ['C'] : [])].filter(r => n[r]).map(r => ['pack', tr`导出${READER[r]}任务包`, `data-r="${r}"`]).concat([['import', tr`导入判读结果`], ...(ready && !run && !none ? [['again', tr`全部重新判一遍`]] : []), ['reads', two ? tr`改成只判一遍` : tr`改成判两遍`]]))}</div></div>`;
  const box = $('#cells');
  box.onclick = e => { const c = e.target.closest('[data-c]'); if (c) { const [pid, i] = c.dataset.c.split(':'), p = S.points[i]; location.hash = `#/e/${S.id}/review/${encodeURIComponent(p.q.id)}/${pid}/${encodeURIComponent(p.id)}`; } };
}
const tally = () => { const t = { a: 0, w: 0, t: 0, u: 0 }; for (const s of Object.values(grid)) for (const c of s) t[c]++; return t; };
const legend = () => { const t = tally(); return ['a', 'w', 't', 'u'].filter(k => t[k]).map(k => `<span class="${k}"><i></i><b>${t[k]}</b>${KIND[k]}</span>`).join(''); };
function cellsHtml() {
  const many = S.x.papers.length > 34;
  return `<div class="cols"><span></span>${S.x.rubric.questions.map(q => `<b style="grid-column:span ${q.points.length}">${esc(/^\d/.test(q.id) ? q.id : q.id.slice(0, lang === 'zh' ? 2 : 6))}</b>`).join('')}</div>` + S.x.papers.map(p => `<div class="cols ${many ? 'thin' : ''}" data-row="${p.id}"><span>${esc(nameOf(p) || p.id)}</span>${[...grid[p.id]].map((k, i) => `<i class="${k}" data-c="${p.id}:${i}" title="${esc(nameOf(p) || p.id)}　${esc(where(i))}　${KIND[k]}"></i>`).join('')}</div>`).join('');
}
const where = i => { const p = S.points[i]; return p.q.points.length > 1 && p.q.type !== 'choice' ? `${qTitle(p.q)} ${pTitle(p)}` : p.q.type === 'choice' ? tr`第 ${p.id} 题` : qTitle(p.q); };
function jobBar(j) {
  if (!j) return '';
  const run = j.state === 'running', n = j.errors.length, used = j.input + j.output;
  return `${run ? `<div class="progress"><i style="width:${j.total ? j.done / j.total * 100 : 0}%"></i></div>` : ''}${run || used ? `<p class="fine">${run ? `${esc(tr(j.phase) || tr`准备中`)} ${j.done} / ${j.total}` : tr`上次`}${used ? `　${tr`用了 ${compact(used)} tokens`}` : ''}</p>` : ''}${n && (!run || j.failed) ? `<details class="errbox"><summary>${tr`${j.failed || n} 处没判成${run ? '' : tr`，再点一次会补上`}`}</summary><ul>${j.errors.slice(-12).map(e => `<li>${esc(tr(e))}</li>`).join('')}</ul></details>` : ''}`;
}
export async function onJob(j) {
  if (!$('#job') || j?.kind !== 'grade') return;
  const was = $('.errbox')?.open;
  $('#job').innerHTML = jobBar(j);
  if (was && $('.errbox')) $('.errbox').open = true;
  if (j.state !== 'running' || Date.now() - tick < 700) return;
  tick = Date.now();
  const next = await api(url('/progress')).catch(() => null); // 只改变了的格子，判到哪亮到哪
  if (!next || !$('#cells')) return;
  for (const [pid, s] of Object.entries(next)) if (s !== grid[pid]) { const row = $$(`[data-row="${pid}"] i`); [...s].forEach((k, i) => { if (grid[pid]?.[i] !== k && row[i]) row[i].className = `${k} lit`; }); }
  grid = next; $('#legend').innerHTML = legend();
  const now = 'ABC'.indexOf(Object.keys(READER).find(r => READER[r] === tr(j.phase))); [...'ABC'].forEach((r, i) => { const e = $('#r' + r); if (e) e.textContent = i < now ? '✓' : i === now ? '…' : e.textContent; });
}
const start = async body => { S.x.job = await api(url('/runs'), { body }); await render($('#view')); document.dispatchEvent(new Event('og:watch')); };
export const actions = {
  run: b => busy(b, () => start({ readers: [...b.dataset.r], ...(b.dataset.sample ? { sample: +b.dataset.sample } : {}) })),
  async again() { const r = S.x.info.reads === 2 ? ['A', 'B'] : ['A']; if (await ask(tr`全部重新判一遍？`, tr`要重新发 ${S.x.papers.length * S.x.rubric.questions.length * r.length} 次请求。你定过的分不受影响。`, tr`重新判`)) await start({ readers: counts.third ? [...r, 'C'] : r, force: true }); },
  async take(b) { // 整题由老师接手：AI 的意见还在，只是每一份都要你点头
    const q = S.x.rubric.questions.find(a => a.id === b.dataset.id);
    if (!await ask(tr`${qTitle(q)}你来判？`, tr`这道题每一份都会给你看，AI 的意见放在旁边参考。`, tr`我来判`)) return;
    const rubric = structuredClone(S.x.rubric);
    rubric.questions.find(a => a.id === q.id).review = 'always';
    await api(url('/rubric'), { method: 'PUT', body: { rev: S.x.rubric_rev, rubric } });
    location.hash = `#/e/${S.id}/review/${encodeURIComponent(q.id)}`;
  },
  async stop() { await api(url('/job'), { method: 'DELETE' }); toast(tr`正在停，判好的都留着`); },
  pack: b => busy(b, () => download(url(`/tasks.zip?reader=${b.dataset.r}`))),
  async reads() { await api(url(''), { method: 'PATCH', body: { title: S.x.info.title, subject: S.x.info.subject, reads: S.x.info.reads === 2 ? 1 : 2 } }); await load(); document.dispatchEvent(new Event('og:top')); await render($('#view')); },
  async import() {
    const [f] = await pick('.json');
    if (!f) return;
    const text = await f.text(), send = dry => fetch(`/api/exams/${S.id}/reads?dry_run=${dry}`, { method: 'POST', body: text, headers: { 'Content-Type': 'application/json' } }).then(async r => { const d = await r.json(); if (!r.ok) throw Error(tr(d.error)); return d; });
    const p = await send(true);
    const d = dialog(`<h2>${tr`导入${READER[p.reader] || p.reader}`}</h2><div class="nums"><div><b>${p.accepted}</b><small>${tr`处可导入`}</small></div>${p.replace ? `<div><b>${p.replace}</b><small>${tr`处会替换`}</small></div>` : ''}${p.rejected ? `<div><b class="warn">${p.rejected}</b><small>${tr`处有问题，跳过`}</small></div>` : ''}</div>
      ${p.errors.length ? `<details class="errbox"><summary>${tr`看看是哪些`}</summary><ul>${p.errors.map(e => `<li>${esc(tr(e))}</li>`).join('')}</ul></details>` : ''}<footer><button data-close>${tr`取消`}</button><button class="primary" id="impOk" ${p.accepted ? '' : 'disabled'}>${tr`导入`}</button></footer>`, 'small');
    $('#impOk').onclick = e => busy(e.target, async () => { await send(false); d.close(); await load(); await render($('#view')); document.dispatchEvent(new Event('og:top')); toast(tr`已导入`, 'good'); });
  },
};
