import { $, $$, esc, fmt, api, toast, fail, ask, busy, dialog, S, load, url, READER } from './core.js';
import * as rubric from './rubric.js';
import * as sheet from './sheet.js';
import * as papers from './papers.js';
import * as grade from './grade.js';
import * as review from './review.js';
import * as results from './results.js';

const TABS = { rubric: ['评分标准', rubric], sheet: ['答题卡', sheet], papers: ['试卷', papers], grade: ['AI 阅卷', grade], review: ['复核', review], results: ['成绩', results] };
let view = null, poll = null, seq = 0;

function stepState() {
  const x = S.x, qs = x.rubric.questions, n = x.papers.length, cells = Object.values(x.cells);
  const pending = cells.filter(c => c.score === null).length, unread = cells.filter(c => ['missing', 'stale'].includes(c.source)).length;
  return {
    rubric: qs.length ? 'ok' : '', sheet: qs.length && qs.every(q => x.template.regions[q.id]) ? 'ok' : '',
    papers: n && x.papers.every(p => p.student_id && p.pages.every(g => g.ok || g.checked)) ? 'ok' : n ? 'part' : '',
    grade: cells.length && !unread ? 'ok' : unread < cells.length ? 'part' : '',
    review: cells.length && !pending ? 'ok' : '', results: x.snapshots.some(s => s.current) ? 'ok' : '',
  };
}
function firstTab() {
  const s = stepState();
  return Object.keys(TABS).find(k => s[k] !== 'ok' && !(k === 'papers' && s[k] === 'part')) || 'results';
}
function top(tab) {
  const brand = `<a class="brand" href="#/"><img src="logo.svg" alt=""><b>Open<i>Grade</i></b></a>`;
  const settings = `<a class="btn ghost" href="#/settings">模型设置</a>`;
  if (!tab) { $('#top').innerHTML = `${brand}<span class="grow"></span>${settings}`; return; }
  const s = stepState(), left = Object.values(S.x.cells).filter(c => c.score === null).length;
  $('#top').innerHTML = `${brand}<span class="crumb" title="${esc(S.x.info.title)}">${esc(S.x.info.title)}</span>
    <nav aria-label="阅卷步骤">${Object.entries(TABS).map(([k, [name]], i) => `<a href="#/e/${S.id}/${k}" class="${k === tab ? 'on' : ''} ${s[k]}" ${k === tab ? 'aria-current="page"' : ''}><em>${s[k] === 'ok' ? '✓' : i + 1}</em>${name}${k === 'review' && left && S.x.papers.length ? `<small>${left}</small>` : ''}</a>`).join('')}</nav>${settings}`;
}
export const refreshTop = () => view?.tab && top(view.tab);
document.addEventListener('og:top', refreshTop);

async function route() {
  const mine = ++seq, parts = location.hash.slice(2).split('/').map(decodeURIComponent);
  clearTimeout(poll);
  if (view?.mod?.leave && await view.mod.leave() === false) return;
  const old = view;
  view = null;
  if ($('#dialog').open) $('#dialog').close();
  const el = $('#view');
  try {
    if (parts[0] === 'e' && parts[1]) {
      S.id = parts[1];
      await load();
      if (mine !== seq) return;
      const tab = TABS[parts[2]] ? parts[2] : firstTab();
      if (tab !== parts[2]) { history.replaceState(null, '', `#/e/${S.id}/${tab}`); }
      document.title = `${S.x.info.title} · OpenGrade`;
      view = { tab, mod: TABS[tab][1] };
      el.className = 'tab-' + tab;
      top(tab);
      await view.mod.render(el, parts.slice(3));
      watch();
    } else {
      document.title = 'OpenGrade 开源阅卷台';
      const mod = parts[0] === 'settings' ? await import('./settings.js') : { render: home, actions: homeActions };
      if (mine !== seq) return;
      view = { mod };
      el.className = '';
      top();
      await mod.render(el);
    }
    if (old?.tab !== view.tab || !view.tab) window.scrollTo(0, 0);
  } catch (e) {
    el.className = '';
    top();
    el.innerHTML = `<div class="empty"><h2>打不开这个页面</h2><p>${esc(e.message)}</p><a class="btn primary" href="#/">回到考试列表</a></div>`;
  }
}

// 后台任务轮询：进行中每秒一次，结束后刷新当前页
async function watch() {
  clearTimeout(poll);
  const id = S.id, current = view;
  let { job } = await api(url('/job')).catch(() => ({}));
  if (view !== current || S.id !== id) return;
  const was = S.x.job?.state;
  S.x.job = job;
  current.mod.onJob?.(job);
  if (job?.state === 'running') poll = setTimeout(watch, 900);
  else if (was === 'running') {
    await load();
    if (view !== current) return;
    top(current.tab);
    await current.mod.render($('#view'), [], true);
    if (job?.state === 'error') toast(job.errors.at(-1) || '任务失败', 'bad');
    else if (job?.state === 'done') toast(job.failed ? `完成，${job.failed} 处失败，可再点一次补判` : '完成', job.failed ? 'bad' : 'good');
  }
}
document.addEventListener('og:watch', watch);

// 所有点击都走 data-act
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]');
  const fn = el && !el.disabled && view?.mod.actions?.[el.dataset.act];
  if (fn) { if (el.tagName === 'A') e.preventDefault(); Promise.resolve(fn(el, e)).catch(fail); }
});
document.addEventListener('keydown', e => {
  if ($('#dialog').open || e.isComposing || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
  view?.mod.key?.(e);
});
window.addEventListener('hashchange', route);
window.addEventListener('beforeunload', e => { if (view?.mod.dirty?.()) e.preventDefault(); });

/* ---------- 考试列表 ---------- */
async function home(el) {
  const list = await api('/exams');
  el.innerHTML = `<div class="wrap home">
    <section class="hero"><div><h1>阅卷，交给 AI 起草，由你落笔。</h1>
      <p><b class="ai">蓝色是 AI 的建议</b><b class="me">红色是你的定分</b>两阅一致的直接汇总，有分歧的才来找你。</p></div>
      <div class="row"><button class="primary big" data-act="create">新建考试</button><button class="big" data-act="demo">先看演示</button></div></section>
    ${list.length ? `<div class="exams">${list.map(card).join('')}</div>` : `<div class="empty line"><h2>还没有考试</h2><p>第一次用，建议先打开演示：12 份虚构答卷，不用配模型，点开就能复核。</p></div>`}</div>`;
}
function card(x) {
  const done = x.cells - x.pending, pct = x.cells ? Math.round(done / x.cells * 100) : 0;
  const state = !x.questions ? '待录入评分标准' : !x.papers ? '待导入试卷' : x.pending ? `${x.pending} 处待定` : '全部定分';
  return `<article class="card exam"><a href="#/e/${x.id}" aria-label="打开 ${esc(x.title)}"><h3>${esc(x.title)}</h3>
    <p>${esc([x.subject, x.created.slice(0, 10)].filter(Boolean).join(' · '))}</p>
    <div class="nums"><span><b>${x.papers}</b> 份</span><span><b>${x.questions}</b> 题</span><span><b>${fmt(x.full)}</b> 分</span></div>
    <div class="bar"><i style="width:${pct}%"></i></div><p class="st ${x.papers && !x.pending ? 'good' : ''}">${x.job?.state === 'running' ? '正在' + esc(x.job.label) + '…' : state}</p></a>
    <button class="icon" data-act="remove" data-id="${x.id}" data-title="${esc(x.title)}" title="删除" aria-label="删除 ${esc(x.title)}">×</button></article>`;
}
const homeActions = {
  create() {
    const d = dialog(`<h2>新建考试</h2><form><label>考试名称<input name="title" required maxlength="80" autofocus placeholder="例如：九年级数学 第三单元检测"></label>
      <label>学科（可不填）<input name="subject" maxlength="40"></label>
      <fieldset><legend>AI 判几遍</legend><label class="opt"><input type="radio" name="reads" value="2" checked><span><b>双阅（推荐）</b>两遍独立判，不一致的交给你</span></label>
      <label class="opt"><input type="radio" name="reads" value="1"><span><b>单阅</b>费用减半，但发现不了 AI 自己的失误</span></label></fieldset>
      <footer><button type="button" data-close>取消</button><button class="primary">创建</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => {
      e.preventDefault();
      const f = new FormData(e.target);
      busy(e.submitter, async () => { const { id } = await api('/exams', { body: { title: f.get('title'), subject: f.get('subject'), reads: +f.get('reads') } }); d.close(); location.hash = `#/e/${id}/rubric`; });
    };
  },
  demo: el => busy(el, async () => { const { id } = await api('/demo', { method: 'POST' }); location.hash = `#/e/${id}/review`; }),
  async remove(el) {
    if (!await ask('删除这场考试？', `「${el.dataset.title}」会移到数据目录的 trash 文件夹，需要时可以手动移回来。`, '删除', true)) return;
    await api('/exams/' + el.dataset.id, { method: 'DELETE' });
    home($('#view'));
  },
};
route();
