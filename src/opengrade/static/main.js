import { $, esc, api, toast, fail, ask, busy, dialog, S, load, url, icon, menu, tr, lang, LANGS, setLang } from './core.js';
import * as rubric from './rubric.js';
import * as sheet from './sheet.js';
import * as papers from './papers.js';
import * as grade from './grade.js';
import * as review from './review.js';
import * as results from './results.js';

const TABS = { rubric: [tr`标准`, rubric], sheet: [tr`答题卡`, sheet], papers: [tr`卷子`, papers], grade: [tr`AI 判`, grade], review: [tr`你来定`, review], results: [tr`成绩`, results] };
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
  const brand = `<a class="brand" href="#/" aria-label="${tr`回到首页`}"><img src="logo.svg" alt=""><b>OpenGrade</b></a>`;
  if (!tab) { $('#top').innerHTML = `${brand}<span class="grow"></span><select id="lang" aria-label="Language">${Object.entries(LANGS).map(([k, n]) => `<option value="${k}" ${k === lang ? 'selected' : ''}>${n}</option>`).join('')}</select><a class="plain" href="#/settings">${tr`设置`}</a>`; $('#lang').onchange = e => setLang(e.target.value); return; }
  const s = stepState(), at = Object.keys(TABS).indexOf(tab);
  $('#top').innerHTML = `${brand}<nav aria-label="${tr`步骤`}">${Object.entries(TABS).map(([k, [name]], i) => `<a href="#/e/${S.id}/${k}" class="${k === tab ? 'on' : ''} ${s[k]}" ${k === tab ? 'aria-current="step"' : ''}><em>${s[k] === 'ok' && k !== tab ? '✓' : i + 1}</em>${name}</a>`).join('')}</nav><a class="plain" href="#/settings">${tr`设置`}</a>`;
  $('#top').style.setProperty('--at', at);
}
// 底部只放一个“下一步”。页面导出 next() 返回 {label, note, run | href, off}
function dock() {
  const n = view?.mod.next?.(), el = $('#dock');
  document.body.classList.toggle('docked', !!n);
  if (!n) { el.innerHTML = ''; return; }
  el.innerHTML = `<span>${n.note || ''}</span>${n.href ? `<a class="btn primary huge" href="${n.href}">${esc(n.label)}</a>` : `<button class="primary huge" ${n.off ? 'disabled' : ''}>${esc(n.label)}</button>`}`;
  if (n.run) $('button', el).onclick = e => busy(e.currentTarget, n.run);
}
document.addEventListener('og:dock', dock);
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
    if (parts[0] === 'demo') { const { id } = await api('/demo?lang=' + lang, { method: 'POST' }); history.replaceState(null, '', `#/e/${id}/review`); return route(); }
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
      await swap(() => view.mod.render(el, parts.slice(3)));
      dock();
      watch();
    } else {
      document.title = tr`OpenGrade 开源阅卷台`;
      const mod = parts[0] === 'settings' ? await import('./settings.js') : { render: home, actions: homeActions };
      if (mine !== seq) return;
      view = { mod };
      el.className = '';
      top();
      await swap(() => mod.render(el, parts.slice(1)));
      dock();
    }
    if (old?.tab !== view.tab || !view.tab) window.scrollTo(0, 0);
  } catch (e) {
    el.className = '';
    top();
    el.innerHTML = `<div class="ask"><h1>${tr`打不开`}</h1><p>${esc(e.message)}</p><a class="btn primary huge" href="#/">${tr`回首页`}</a></div>`;
    dock();
  }
}

// 页面之间柔和过渡，浏览器不支持就直接切换
async function swap(paint) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return paint();
  await document.startViewTransition(paint).updateCallbackDone;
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
    dock();
    if (job?.state === 'error') toast(tr(job.errors.at(-1)) || tr`任务失败`, 'bad');
    else if (job?.state === 'done' && job.failed) toast(tr`${job.failed} 处没成功`, 'bad');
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

/* ---------- 首页：像一叠卷子 ---------- */
async function home(el) {
  const list = await api('/exams');
  if (!list.length) {
    el.innerHTML = `<div class="ask"><img class="biglogo" src="logo.svg" alt=""><h1>${tr`AI 先判，你来定`}</h1><button class="primary huge" data-act="create">${tr`开始一场考试`}</button><button class="link" data-act="demo">${tr`先看看演示`}</button></div>`;
    return;
  }
  el.innerHTML = `<div class="wrap"><div class="shelf"><button class="sheetcard new" data-act="create"><span class="thumb">${icon('plus')}</span><b>${tr`新考试`}</b></button>${list.map(card).join('')}</div><button class="link center-block" data-act="demo">${tr`打开演示考试`}</button></div>`;
}
function card(x) {
  const pct = x.cells ? Math.round((x.cells - x.pending) / x.cells * 100) : 0;
  const state = x.job?.state === 'running' ? tr`${tr(x.job.label)}中…` : !x.questions ? tr`填评分标准` : !x.papers ? tr`放卷子` : x.pending ? tr`还有 ${x.pending} 处` : tr`已定完`;
  return `<div class="sheetcard"><a href="#/e/${x.id}"><span class="thumb">${x.template ? `<img loading="lazy" alt="" src="/api/exams/${x.id}/template/0.jpg?w=420">` : icon('page')}${x.cells && pct < 100 ? `<i class="meter" style="width:${pct}%"></i>` : ''}</span><b>${esc(x.title)}</b><small>${esc([x.subject, state].filter(Boolean).join('　'))}</small></a>${menu([['rename', tr`改名`, `data-id="${x.id}" data-title="${esc(x.title)}" data-subject="${esc(x.subject)}" data-reads="${x.reads}"`], ['remove', tr`删除`, `data-id="${x.id}" data-title="${esc(x.title)}"`]])}</div>`;
}
const homeActions = {
  create() {
    const d = dialog(`<form class="onefield"><h2>${tr`给这场考试起个名`}</h2><input name="title" required maxlength="80" autofocus placeholder="${tr`九年级数学 第三单元`}"><footer><button class="primary huge">${tr`开始`}</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); busy(e.submitter, async () => { const { id } = await api('/exams', { body: { title: e.target.elements.title.value, lang } }); d.close(); location.hash = `#/e/${id}/rubric`; }); };
  },
  demo: el => busy(el, async () => { const { id } = await api('/demo?lang=' + lang, { method: 'POST' }); location.hash = `#/e/${id}/review`; }),
  rename(el) {
    const { id, title, subject, reads } = el.dataset, d = dialog(`<form><h2>${tr`改名`}</h2><label>${tr`名称`}<input name="title" required maxlength="80" value="${esc(title)}"></label><label>${tr`学科`}<input name="subject" maxlength="40" value="${esc(subject)}" placeholder="${tr`可不填`}"></label><footer><button type="button" data-close>${tr`取消`}</button><button class="primary">${tr`好了`}</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); busy(e.submitter, async () => { await api('/exams/' + id, { method: 'PATCH', body: { title: e.target.elements.title.value, subject: e.target.elements.subject.value, reads: +reads } }); d.close(); home($('#view')); }); };
  },
  async remove(el) { if (!await ask(tr`删除这场考试？`, tr`「${el.dataset.title}」会移到回收文件夹。`, tr`删除`, true)) return; await api('/exams/' + el.dataset.id, { method: 'DELETE' }); if (S.id === el.dataset.id) S.id = null; home($('#view')); },
};
route();
