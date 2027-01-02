// 设置：判读分工 / 模型服务 / 插件。改动立即保存，没有总的保存按钮。
import { $, $$, esc, api, ask, toast, busy, dialog, S, READER, icon, stepper, redock, tr } from './core.js';
let D, P, tab = 'models', el;
const TABS = { models: tr`接 AI`, flow: tr`谁来判`, plugins: tr`插件` };
const isLocal = url => /\/\/(127\.|localhost|\[::1\]|192\.168\.|10\.)/.test(url);
const tested = () => JSON.parse(localStorage.getItem('og:tested') || '{}');

export async function render(view, [want] = []) {
  el = view;
  [D, P] = await Promise.all([api('/settings'), api('/plugins')]);
  tab = TABS[want] ? want : 'models';
  draw();
}
function draw() {
  el.innerHTML = `<div class="settings"><nav class="setnav" aria-label="${tr`设置`}">${Object.entries(TABS).map(([k, n]) => `<a href="#/settings/${k}" class="${k === tab ? 'on' : ''}" ${k === tab ? 'aria-current="page"' : ''}>${n}</a>`).join('')}</nav><section>${{ flow, models, plugins }[tab]()}</section></div>`;
  $$('[data-reader]', el).forEach(s => s.onchange = () => { D.readers[s.dataset.reader] = s.value || null; save(tr`已保存`); });
}
// 从考试里过来接 AI 的，接好能一步回去
export const next = () => S.id && S.x && D.profiles.some(p => p.model) ? { label: tr`回去阅卷`, note: esc(S.x.info.title), href: `#/e/${S.id}` } : null;
const clean = p => { const { has_key, ...rest } = p; return rest; };
async function save(text) {
  D = await api('/settings', { method: 'PUT', body: { profiles: D.profiles.map(clean), readers: D.readers, concurrency: D.concurrency } });
  draw();
  redock();
  if (text) toast(text, 'good');
}
/* ---------- 判读分工 ---------- */
function flow() {
  const choose = r => `<select data-reader="${r}" aria-label="${tr`${READER[r]}用谁`}"><option value="">${r === 'C' ? tr`前两家各看一眼` : tr`请选择`}</option>${r === 'C' ? `<option value="none" ${D.readers.C === 'none' ? 'selected' : ''}>${tr`不要三阅，直接交给我`}</option>` : ''}${D.profiles.length ? `<optgroup label="${tr`模型`}">${D.profiles.map(p => `<option value="${p.id}" ${D.readers[r] === p.id ? 'selected' : ''}>${esc(p.name)}${p.model ? ' · ' + esc(p.model) : ''}</option>`).join('')}</optgroup>` : ''}${D.judges.length ? `<optgroup label="${tr`插件`}">${D.judges.map(j => `<option value="${esc(j.id)}" ${D.readers[r] === j.id ? 'selected' : ''}>${esc(j.name)}</option>`).join('')}</optgroup>` : ''}</select>`;
  const who = r => D.profiles.find(p => p.id === D.readers[r]), a = who('A'), b = who('B'), same = a && b && a.model === b.model && a.base_url === b.base_url;
  if (!D.profiles.length && !D.judges.length) return `<div class="ask"><h1>${tr`先接一个 AI`}</h1><a class="btn primary huge" href="#/settings/models">${tr`去接`}</a></div>`;
  return `<div class="rowsx">${['A', 'B', 'C'].map(r => `<label><b>${READER[r]}</b><span>${{ A: tr`对着答案判`, B: tr`先盲抄，再对答案`, C: tr`前两遍谈不拢的，放大再看` }[r]}</span>${choose(r)}</label>`).join('')}</div>
    ${same ? `<p class="warn">${tr`两遍用了同一个 AI，会一起看错，也没法三阅。再接一家，要你定的能少一半`}</p>` : ''}
    <h2>${tr`一次同时判`}</h2><div class="rowsx"><div><b>${tr`${D.concurrency} 题`}</b><span>${tr`越大越快。老提示“太频繁”就调小`}</span>${stepper('conc', D.concurrency, '', '')}</div></div>`;
}
/* ---------- 模型服务 ---------- */
function models() {
  const t = tested(), state = p => { const x = t[p.id]; return !p.model ? tr`还没选模型` : x?.model !== p.model ? p.model : x.ok ? tr`${p.model}　✓ 能看图` : tr`${p.model}　没测试通过`; };
  return `${D.profiles.length ? `<h2>${tr`已接上`}</h2><div class="rowsx">${D.profiles.map((p, i) => `<button data-act="edit" data-i="${i}"><b>${esc(p.name)}</b><span class="${t[p.id]?.ok === false ? 'warn' : ''}">${esc(state(p))}</span>${isLocal(p.base_url) ? `<small>${tr`${icon('shield')}在本机`}</small>` : ''}${icon('arrow')}</button>`).join('')}</div><h2>${tr`再接一个`}</h2>` : `<h1>${tr`接哪家的 AI？`}</h1>`}
    <div class="brands">${D.presets.map((p, i) => { const [, name, note] = p.name.match(/^(.*?)(?:（(.*)）)?$/); return `<button data-act="add" data-i="${i}"><b>${esc(p.base_url ? tr(name) : tr`其他`)}</b><small>${esc(isLocal(p.base_url) ? tr`在本机，不联网` : tr(note) || (p.base_url ? '' : tr`兼容 OpenAI`))}</small></button>`; }).join('')}</div>`;
}
function editor(p, isNew) {
  const hint = tr`会并入请求，例如 {"temperature": 0}`, known = D.presets.find(x => x.base_url && x.base_url === p.base_url) || {}, local = isLocal(p.base_url), ollama = local && known.base_url;
  let list = known.models || [], other = !list.length || (p.model && !list.some(m => m[0] === p.model));
  if (!p.model && !other) p.model = list[0][0];
  const d = dialog(`<form class="svcform"><h2>${esc(p.name)}</h2>
    ${p.base_url && (isNew || known.base_url) ? '' : `<label>${tr`接口地址`}<input name="base_url" value="${esc(p.base_url)}" placeholder="https://…/v1" spellcheck="false" required></label>`}
    ${ollama ? '<input name="api_key" type="hidden">' : `<div class="keyof"><label>${tr`密钥`}<input name="api_key" type="password" autocomplete="off" ${isNew && p.base_url ? 'autofocus' : ''} placeholder="${p.has_key ? tr`已保存，不改就留空` : local ? tr`本机模型可以不填` : tr`粘贴到这里`}"></label>${known.keys ? `<a href="${esc(known.keys)}" target="_blank" rel="noreferrer">${tr`去拿密钥`}</a>` : ''}</div>`}
    <div class="models" role="radiogroup" aria-label="${tr`用哪个型号`}"></div>
    <label class="othermodel">${tr`型号名`}<div class="keyrow"><input name="model" list="modelList" value="${esc(p.model)}" placeholder="${tr`要选能看图的模型`}" spellcheck="false"><button type="button" id="mGet">${tr`获取列表`}</button></div><datalist id="modelList"></datalist></label>
    <p class="result" role="status"></p>
    <details><summary>${tr`更多选项`}</summary><label>${tr`显示名称`}<input name="name" value="${esc(p.name)}"></label><label>${tr`接口类型`}<select name="kind">${D.kinds.map(k => `<option value="${esc(k.id)}" ${p.kind === k.id ? 'selected' : ''}>${esc(tr(k.name))}</option>`).join('')}</select></label>
      <label>${tr`附加参数（JSON）`}<textarea name="extra" rows="2" spellcheck="false" placeholder="${esc(hint)}">${esc(Object.keys(p.extra || {}).length ? JSON.stringify(p.extra) : '')}</textarea></label></details>
    <footer>${isNew ? '' : `<button type="button" class="link" id="mDrop">${tr`移除`}</button><span class="grow"></span>`}<button type="button" data-close>${tr`取消`}</button><button class="primary huge">${tr`接上`}</button></footer></form>`, 'small');
  const f = $('form', d), say = (t, c = '') => { const r = $('.result', f); r.textContent = t; r.className = 'result ' + c; };
  const read = () => {
    let extra = {};
    try { if (f.extra.value.trim()) extra = JSON.parse(f.extra.value); } catch { throw Error(tr`附加参数不是有效的 JSON`); }
    return { id: p.id, name: f.name.value.trim() || p.name, kind: f.kind.value, base_url: f.base_url?.value.trim() || p.base_url, model: f.model.value.trim(), api_key: f.api_key.value.trim(), extra };
  };
  // 常用型号点一下就行，冷门的才需要手填
  const chips = () => {
    $('.models', f).innerHTML = list.length ? list.map(([id, note]) => `<button type="button" role="radio" data-m="${esc(id)}" aria-checked="${!other && f.model.value === id}"><b>${esc(id.split('/').at(-1))}</b>${note ? `<small>${tr(note)}</small>` : ''}</button>`).join('') + (ollama ? '' : `<button type="button" role="radio" data-m="" aria-checked="${!!other}"><b>${tr`其他型号`}</b></button>`) : '';
    $('.othermodel', f).hidden = !other;
  };
  $('.models', f).onclick = e => { const b = e.target.closest('[data-m]'); if (!b) return; other = !b.dataset.m; f.model.value = b.dataset.m; chips(); if (other) f.model.focus(); };
  const fetchList = async () => {
    say(tr`正在获取…`);
    try {
      const { models: m } = await api('/settings/models', { body: { profile: read() } });
      if (ollama) { list = m.map(x => [x, '']); other = !m.length; f.model.value ||= m[0] || ''; chips(); return say(m.length ? '' : tr`Ollama 里还没有模型，先下载一个能看图的`, 'bad'); }
      $('#modelList').innerHTML = m.map(x => `<option value="${esc(x)}">`).join(''); say(tr`共 ${m.length} 个，点输入框挑选，或输入几个字筛选`, 'good'); f.model.focus();
    } catch (x) { say(ollama ? tr`没找到 Ollama，先装好并打开它` : x.message, 'bad'); }
  };
  chips();
  $('#mGet').onclick = e => busy(e.target, fetchList);
  if (ollama) fetchList();
  if (!isNew) $('#mDrop').onclick = async () => { if (!await ask(tr`移除这个服务？`, tr`「${p.name}」的密钥会一起删掉。`, tr`移除`, true)) return; D.profiles = D.profiles.filter(x => x.id !== p.id); for (const r in D.readers) if (D.readers[r] === p.id) D.readers[r] = null; await save(tr`已移除`); };
  f.onsubmit = e => { e.preventDefault(); busy(e.submitter, async () => {
    try {
      const q = read(), at = D.profiles.findIndex(x => x.id === p.id), before = structuredClone(D);
      if (!q.model) return say(tr`请填模型名，或点“获取列表”挑一个`, 'bad');
      at < 0 ? D.profiles.push(q) : D.profiles[at] = q;
      for (const r of ['A', 'B']) D.readers[r] ||= p.id;
      if (at < 0 && D.readers.B === D.readers.A) D.readers.B = p.id;   // 两遍用两家，才不会一起看错
      try { await save(); } catch (x) { D = before; throw x; }
      say(tr`已保存，正在让它认一张图…`);
      const r = await test(q.id);
      if (r.ok) { d.close(); toast(tr`${q.name} 接上了`, 'good'); } else say(r.text, 'bad');
    } catch (x) { say(x.message, 'bad'); }
  }); };
}
async function test(id) {
  const p = D.profiles.find(x => x.id === id);
  let r;
  try { r = await api('/settings/test', { body: { profile: clean(p) } }); if (!r.ok) r.text = tr`能连上，但没认出图里的 ${r.expected}，它回答「${r.got}」。请换一个能看图的模型`; } catch (e) { r = { ok: false, text: e.message }; }
  localStorage.setItem('og:tested', JSON.stringify({ ...tested(), [id]: { ok: r.ok, seconds: r.seconds, model: p.model } }));
  if (tab === 'models') draw();
  return r;
}
/* ---------- 插件 ---------- */
function plugins() {
  return `${P.plugins.length ? `<div class="rowsx">${P.plugins.map(p => `<div><b>${esc(p.name)}</b><span>${esc(p.about || tr`作者没写说明`)}${p.error ? `<em class="warn">${esc(tr(p.error))}</em>` : ''}</span><button class="switch" role="switch" aria-checked="${p.enabled}" aria-label="${tr`启用${esc(p.name)}`}" data-act="plug" data-id="${esc(p.id)}"></button></div>`).join('')}</div>` : `<div class="ask"><h1>${tr`还没有插件`}</h1><p>${tr`把插件文件放进文件夹，再点刷新`}</p></div>`}
    <div class="row"><button data-act="copy" data-text="${esc(P.folder)}">${tr`复制文件夹位置`}</button><button data-act="rescan">${tr`刷新`}</button><a class="btn link" href="https://github.com/fade2373/open-grade/blob/main/docs/%E6%8F%92%E4%BB%B6%E5%BC%80%E5%8F%91.md" target="_blank" rel="noreferrer">${tr`自己写一个`}</a></div>`;
}
export const actions = {
  step(b) { D.concurrency = Math.min(32, Math.max(1, D.concurrency + +b.dataset.d)); return save(); },
  add(b) { const p = D.presets[b.dataset.i]; editor({ id: Math.random().toString(16).slice(2, 10), name: p.base_url ? tr(p.name.replace(/（.*/, '')) : tr`自定义服务`, kind: p.kind, base_url: p.base_url, model: '', extra: {} }, true); },
  edit: b => editor(D.profiles[b.dataset.i], false),
  copy: async b => { await navigator.clipboard.writeText(b.dataset.text); toast(tr`已复制`, 'good'); },
  rescan: b => busy(b, async () => { P = await api('/plugins'); draw(); toast(tr`找到 ${P.plugins.length} 个插件`); }),
  plug: b => busy(b, async () => {
    const on = b.getAttribute('aria-checked') !== 'true', p = P.plugins.find(x => x.id === b.dataset.id);
    if (on && !await ask(tr`启用「${p.name}」？`, tr`插件是一段程序，能读到你的全部考试数据，也可能联网。请确认来源可信。`, tr`启用`)) return;
    P = await api('/plugins/' + encodeURIComponent(p.id), { method: 'PUT', body: { enabled: on } });
    D = await api('/settings'); draw(); toast(on ? tr`已启用` : tr`已停用`, 'good');
  }),
};
