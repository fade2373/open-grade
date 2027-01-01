import { $, esc, api, toast, ask, pick, busy, dialog, download, S, load, url, READER } from './core.js';
let settings, counts;

export async function render(el) {
  const x = S.x, ready = x.papers.length && x.rubric.questions.length;
  if (!ready) {
    el.innerHTML = `<div class="wrap narrow"><div class="head"><div><h1>AI 阅卷</h1></div></div><div class="empty line"><h2>还差一点准备</h2><p>${x.rubric.questions.length ? '先导入试卷。' : '先录入评分标准。'}</p>
      <a class="btn primary" href="#/e/${S.id}/${x.rubric.questions.length ? 'papers' : 'rubric'}">去准备</a></div></div>`;
    return;
  }
  const first = x.info.reads === 2 ? ['A', 'B'] : ['A'];
  [settings, counts] = await Promise.all([api('/settings'), api(url('/runs/plan'), { body: { readers: ['A', 'B', 'C'] } })]);
  const n = counts.calls, todo = first.reduce((a, r) => a + n[r], 0), job = x.job?.kind === 'grade' ? x.job : null, run = job?.state === 'running';
  const isDemo = x.demo && !Object.values(settings.readers).some(Boolean);
  const model = r => isDemo ? '内置演示结果' : settings.profiles.find(p => p.id === settings.readers[r]);
  const label = r => { const m = model(r); return typeof m === 'string' ? m : m ? `${esc(m.name)} · ${esc(m.model || '没填模型名')}` : '<b class="warn">还没选模型</b>'; };
  const per = x.papers.length * x.rubric.questions.length;
  const hosts = [...new Set([...first, 'C'].map(model).filter(m => m?.base_url).map(m => m.base_url.split('/')[2]))];
  const cells = Object.values(x.cells), dispute = cells.filter(c => ['conflict', 'doubt'].includes(c.source)).length;
  el.innerHTML = `<div class="wrap narrow"><div class="head"><div><h1>AI 阅卷</h1><p>AI 只写建议分，不会改动你已经定下的分数。中途停下也不浪费，再点就接着判。</p></div></div>
    <div id="job">${jobBar(job)}</div>
    ${counts.no_region.length ? `<p class="card pad warnbox">这些题还没画框，AI 看不到作答：${esc(counts.no_region.join('、'))}。<a href="#/e/${S.id}/sheet">去画框</a></p>` : ''}
    <div class="readers">${first.map(r => `<section class="card pad"><small>${READER[r]}</small><h3>${label(r)}</h3><div class="bar ai"><i style="width:${(1 - n[r] / per) * 100}%"></i></div><p>${n[r] ? `还有 <b>${n[r]}</b> 次要判` : '已判完'}</p></section>`).join('')}
      ${x.info.reads === 2 ? `<section class="card pad"><small>仲裁</small><h3>${model('C') ? label('C') : '未设置'}</h3><div class="bar ai"><i style="width:${todo ? 0 : n.C ? 0 : 100}%"></i></div><p>${todo ? '等两阅判完' : n.C ? `<b>${n.C}</b> 次分歧可以先仲裁` : '没有需要仲裁的'}</p></section>` : ''}</div>
    <section class="card pad"><div class="row">
      <button class="primary big" data-act="run" data-r="${first.join('')}" ${run || !todo ? 'disabled' : ''}>${todo ? `开始阅卷（${todo} 次请求）` : '两阅已完成'}</button>
      ${x.papers.length > 5 && todo ? `<button data-act="run" data-r="${first.join('')}" data-sample="5" ${run ? 'disabled' : ''}>先试判 5 份</button>` : ''}
      ${!todo && n.C && model('C') ? `<button class="primary big" data-act="run" data-r="C" ${run ? 'disabled' : ''}>仲裁 ${n.C} 次分歧</button>` : ''}
      <span class="grow"></span>${!todo ? `<a class="btn ${n.C && model('C') ? '' : 'primary'}" href="#/e/${S.id}/review">去复核${dispute ? `（${dispute} 处分歧）` : ''}</a>` : ''}</div>
      <p class="hint">${isDemo ? '演示考试用的是预先写好的结果，不联网，也不花钱。' : hosts.length ? `题图会发送到 ${esc(hosts.join('、'))}，${x.template.masks.length ? '姓名区已涂掉' : '<b class="warn">还没画姓名区，学生姓名可能会一起发出去</b>'}。一次请求判一份卷子的一道题，费用由模型服务商收取。` : '<a href="#/settings">先去设置模型</a>，或者用下面的任务包。'}</p></section>
    <section class="card pad"><h2>不用接口，交给外部 Agent 判</h2><p class="hint">导出任务包，给 Claude Code、Codex 等能看图的 Agent；判完把 result.json 导回来。格式和校验与内置 AI 完全一样。</p>
      <div class="row">${[...first, ...(x.info.reads === 2 ? ['C'] : [])].map(r => `<button data-act="pack" data-r="${r}" ${n[r] ? '' : 'disabled'}>导出${READER[r]}任务包</button>`).join('')}<button data-act="import" ${run ? 'disabled' : ''}>导入结果</button></div></section></div>`;
}
function jobBar(j) {
  if (!j) return '';
  const run = j.state === 'running', tokens = j.input + j.output;
  const errs = j.errors.length ? `<details ${run ? '' : 'open'}><summary>${j.failed || j.errors.length} 处没判成</summary><ul>${j.errors.slice(-12).map(e => `<li>${esc(e)}</li>`).join('')}</ul></details>` : '';
  if (!run && !errs) return '';
  return `<div class="card pad progress wrapx"><b>${run ? esc(j.phase || '准备中') : j.state === 'error' ? '已中止' : '上次运行'}</b><div class="bar ai"><i style="width:${j.total ? j.done / j.total * 100 : 0}%"></i></div><span>${j.done} / ${j.total}</span>
    ${tokens ? `<small>已用 ${(tokens / 1000).toFixed(1)}k tokens</small>` : ''}${run ? '<button data-act="stop">停止</button>' : ''}${errs}</div>`;
}
export function onJob(j) { if ($('#job') && j?.kind === 'grade') $('#job').innerHTML = jobBar(j); }

export const actions = {
  run: el => busy(el, async () => {
    const body = { readers: [...el.dataset.r] };
    if (el.dataset.sample) body.sample = +el.dataset.sample;
    S.x.job = await api(url('/runs'), { body });
    await render($('#view'));
    document.dispatchEvent(new Event('og:watch'));
  }),
  async stop() { await api(url('/job'), { method: 'DELETE' }); toast('正在停止，已判好的都保留'); },
  pack: el => busy(el, () => download(url(`/tasks.zip?reader=${el.dataset.r}`))),
  async import() {
    const [f] = await pick('.json');
    if (!f) return;
    const text = await f.text(), send = dry => fetch(`/api/exams/${S.id}/reads?dry_run=${dry}`, { method: 'POST', body: text, headers: { 'Content-Type': 'application/json' } }).then(async r => { const d = await r.json(); if (!r.ok) throw Error(d.error); return d; });
    const p = await send(true);
    const d = dialog(`<h2>导入${p.reader}结果</h2><p>可导入 <b>${p.accepted}</b> 处${p.replace ? `，其中 ${p.replace} 处会替换之前的${p.reader}` : ''}${p.rejected ? `；<b class="warn">${p.rejected} 处有问题，不会导入</b>` : ''}。你定过的分不受影响。</p>
      ${p.errors.length ? `<ul class="errs">${p.errors.map(e => `<li>${esc(e)}</li>`).join('')}</ul>` : ''}<footer><button data-close>取消</button><button class="primary" id="impOk" ${p.accepted ? '' : 'disabled'}>导入 ${p.accepted} 处</button></footer>`, 'small');
    $('#impOk').onclick = e => busy(e.target, async () => { await send(false); d.close(); await load(); await render($('#view')); document.dispatchEvent(new Event('og:top')); toast('已导入', 'good'); });
  },
};
