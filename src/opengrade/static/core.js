// 公用小工具：请求、弹窗、提示、事件分发。没有框架，也没有构建步骤。
import { tr } from './i18n.js';
export * from './ui.js';
export * from './i18n.js';
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const fmt = n => n == null ? '—' : String(+(+n).toFixed(2));
export const range = t => t.low === t.high ? fmt(t.low) : `${fmt(t.low)}–${fmt(t.high)}`;

export async function api(path, { method, body, form } = {}) {
  let r;
  try {
    r = await fetch('/api' + path, {
      method: method || (body !== undefined || form ? 'POST' : 'GET'),
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: form || (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch { throw Error(tr`连不上 OpenGrade，请确认启动窗口还开着`); }
  const data = (r.headers.get('content-type') || '').includes('json') ? await r.json() : null;
  if (!r.ok) throw Object.assign(Error(tr(data?.error) || tr`请求失败（${r.status}）`), { status: r.status });
  return data;
}

let toastTimer;
export function toast(text, kind = '', action) {
  const el = $('#toast');
  el.className = 'on ' + kind;
  el.innerHTML = `<span>${esc(text)}</span>${action ? `<button>${esc(action.label)}</button>` : ''}`;
  if (action) $('button', el).onclick = () => { el.className = ''; action.run(); };
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.className = '', kind === 'bad' ? 7000 : action ? 6000 : 2600);
}
export const fail = e => { console.error(e); toast(e.message || String(e), 'bad'); };

export function dialog(html, cls = '') {
  const d = $('#dialog');
  d.className = cls;
  d.innerHTML = html;
  d.onclick = e => { if (e.target === d || e.target.closest('[data-close]')) d.close(); };
  if (!d.open) d.showModal();
  return d;
}
export const ask = (title, text, ok = tr`确定`, danger = false) => new Promise(done => {
  const d = dialog(`<h2>${esc(title)}</h2><p class="pre">${esc(text)}</p><footer><button data-close>${tr`取消`}</button><button class="${danger ? 'danger' : 'primary'}" id="askOk">${esc(ok)}</button></footer>`, 'small');
  let yes = false;
  $('#askOk').onclick = () => { yes = true; d.close(); };
  const closed = () => { // 上一个弹窗的 close 事件可能迟到，这时新弹窗还开着，不能当成取消
    if (d.open) return;
    d.removeEventListener('close', closed);
    done(yes);
  };
  d.addEventListener('close', closed);
});
export const pick = (accept, multiple = false) => new Promise(done => {
  const i = Object.assign(document.createElement('input'), { type: 'file', accept, multiple });
  i.onchange = () => done([...i.files]);
  i.oncancel = () => done([]);
  i.click();
});
export const formOf = (files, extra = {}, field = 'files') => {
  const f = new FormData();
  files.forEach(x => f.append(field, x));
  Object.entries(extra).forEach(([k, v]) => f.append(k, v));
  return f;
};
export async function busy(el, work) { // 按钮防连点
  if (el) { if (el.disabled) return; el.disabled = true; el.classList.add('busy'); }
  try { return await work(); } catch (e) { fail(e); } finally { if (el?.isConnected) { el.disabled = false; el.classList.remove('busy'); } }
}

// 带下载错误提示的导出：直接点链接遇到 409 会把 JSON 存成文件
export async function download(path) {
  const r = await fetch('/api' + path);
  if (!r.ok) throw Object.assign(Error(tr((await r.json().catch(() => ({}))).error) || tr`导出失败`), { status: r.status });
  const name = decodeURIComponent((r.headers.get('content-disposition') || '').split("UTF-8''")[1] || 'download');
  const url = URL.createObjectURL(await r.blob());
  Object.assign(document.createElement('a'), { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export const TYPES = { choice: tr`选择`, fill: tr`填空`, open: tr`解答`, drawing: tr`作图` };
export const READER = { A: tr`一阅`, B: tr`二阅`, C: tr`三阅` };
export const STATUS = { ok: tr`可判分`, blank: tr`空白`, unclear: tr`看不清`, image: tr`图有问题`, dispute: tr`标准没覆盖` };
export const SOURCE = { teacher: tr`教师已定`, held: tr`暂留`, agreed: tr`两阅一致`, single: tr`单阅建议`, arbitrated: tr`三阅定的`, conflict: tr`两阅分歧`, uneven: tr`同样的答案给了不同的分`, doubt: tr`AI 拿不准`, always: tr`须过目`, missing: tr`还没判`, stale: tr`标准已变，需重判` };

// 当前考试
export const S = { id: null, x: null };
export const url = p => `/exams/${S.id}${p}`;
export async function load() {
  S.x = await api(url(''));
  S.points = S.x.rubric.questions.flatMap(q => q.points.map(p => ({ ...p, q })));
  S.byPoint = Object.fromEntries(S.points.map(p => [p.id, p]));
  S.student = Object.fromEntries(S.x.students.map(s => [s.id, s]));
  return S.x;
}
export const nameOf = paper => S.student[paper.student_id]?.name || '';
export const qTitle = q => /^\d/.test(q.id) ? tr`第 ${q.id} 题` : q.id;
export const pTitle = p => p.label || p.id.replace(/^.+\.(\d+)$/, '($1)');   // 没写小问号的，17.2 显示成 (2)
export const cropUrl = (pid, q, extra = '') => `/api/exams/${S.id}/papers/${pid}/crop.jpg?q=${encodeURIComponent(q)}&k=${keyOf(pid, q)}${extra}`;
function keyOf(pid, q) { // 图片长缓存，靠指纹换地址
  const point = S.x.rubric.questions.find(x => x.id === q)?.points[0];
  return S.x.cells[`${pid}/${point?.id}`]?.fingerprint || '';
}
