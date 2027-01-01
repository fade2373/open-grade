import { $, $$, esc, api, toast, busy, READER } from './core.js';
let D, touched = false;
export const dirty = () => touched;

export async function render(el) {
  D = await api('/settings');
  touched = false;
  draw(el);
}
function draw(el = $('#view')) {
  el.innerHTML = `<div class="wrap narrow"><div class="head"><div><h1>模型设置</h1><p>用你自己的账号，接任何能看图的大模型。密钥只存在这台电脑上。</p></div>
      <button class="primary" data-act="save">保存</button></div>
    <section class="card pad"><h2>谁来判</h2><p class="hint">一阅和二阅用两家不同的模型，更容易互相查出错误。</p>
      <div class="cols3">${Object.keys(READER).map(r => `<label>${READER[r]}<select data-reader="${r}"><option value="">${r === 'C' ? '不设仲裁' : '请选择'}</option>${D.profiles.map(p => `<option value="${p.id}" ${D.readers[r] === p.id ? 'selected' : ''}>${esc(p.name)}${p.model ? ' · ' + esc(p.model) : ''}</option>`).join('')}</select></label>`).join('')}</div>
      <label class="inline">同时判几题<input type="number" min="1" max="32" id="conc" value="${D.concurrency}"><span class="hint">经常提示“请求太频繁”就调小</span></label></section>
    ${D.profiles.map(profile).join('')}
    <section class="card pad add"><h2>添加模型服务</h2><div class="chips">${D.presets.map((p, i) => `<button data-act="add" data-i="${i}">${esc(p.name)}</button>`).join('')}</div></section></div>`;
  el.oninput = e => { touched = true; sync(); };
}
function profile(p, i) {
  return `<section class="card pad prof" data-p="${i}"><div class="head2"><input class="title" data-f="name" value="${esc(p.name)}" aria-label="名称"><button class="link bad" data-act="drop" data-i="${i}">移除</button></div>
    <div class="cols2"><label>接口地址<input data-f="base_url" value="${esc(p.base_url)}" placeholder="https://…/v1" spellcheck="false"></label>
      <label>密钥<input data-f="api_key" type="password" autocomplete="off" placeholder="${p.has_key ? '已保存，不改就留空' : 'sk-…（本机模型可不填）'}" value="${esc(p.api_key || '')}"></label>
      <label>模型名<input data-f="model" list="m${i}" value="${esc(p.model)}" placeholder="要选能看图的模型" spellcheck="false"><datalist id="m${i}"></datalist></label>
      <label>接口类型<select data-f="kind"><option value="openai" ${p.kind === 'openai' ? 'selected' : ''}>OpenAI 兼容</option><option value="anthropic" ${p.kind === 'anthropic' ? 'selected' : ''}>Anthropic</option></select></label></div>
    <details><summary>附加参数</summary><textarea data-f="extra" rows="2" spellcheck="false" placeholder='JSON，会并入请求，例如 {"temperature": 0}'>${esc(typeof p.extra === 'string' ? p.extra : Object.keys(p.extra || {}).length ? JSON.stringify(p.extra) : '')}</textarea></details>
    <div class="row"><button data-act="models" data-i="${i}">获取模型列表</button><button data-act="test" data-i="${i}">测试看图</button><span class="result" role="status"></span></div></section>`;
}
function sync() {
  $$('[data-p]').forEach(s => { const p = D.profiles[s.dataset.p]; $$('[data-f]', s).forEach(i => p[i.dataset.f] = i.value); });
  $$('[data-reader]').forEach(s => D.readers[s.dataset.reader] = s.value || null);
  D.concurrency = +$('#conc').value || 4;
}
function clean(p) {
  let extra = p.extra || {};
  if (typeof extra === 'string') { try { extra = extra.trim() ? JSON.parse(extra) : {}; } catch { throw Error(`「${p.name}」的附加参数不是有效的 JSON`); } }
  const { has_key, ...rest } = p;
  return { ...rest, extra };
}
const say = (i, text, cls) => { const r = $(`[data-p="${i}"] .result`); r.textContent = text; r.className = 'result ' + cls; };
export const actions = {
  add(el) {
    sync();
    const preset = D.presets[el.dataset.i], id = Math.random().toString(16).slice(2, 10);
    D.profiles.push({ id, name: preset.name.replace(/（.*/, ''), kind: preset.kind, base_url: preset.base_url, model: '', extra: {} });
    for (const r of ['A', 'B']) D.readers[r] ||= id;
    touched = true; draw();
    $$('.prof').at(-1).scrollIntoView({ block: 'center' });
  },
  drop(el) { sync(); const [p] = D.profiles.splice(el.dataset.i, 1); for (const r in D.readers) if (D.readers[r] === p.id) D.readers[r] = null; touched = true; draw(); },
  save: el => busy(el, async () => {
    sync();
    D = await api('/settings', { method: 'PUT', body: { profiles: D.profiles.map(clean), readers: D.readers, concurrency: D.concurrency } });
    touched = false; draw(); toast('已保存', 'good');
  }),
  models: el => busy(el, async () => {
    sync(); const i = el.dataset.i; say(i, '正在获取…', '');
    try {
      const { models } = await api('/settings/models', { body: { profile: clean(D.profiles[i]) } });
      $('#m' + i).innerHTML = models.map(m => `<option value="${esc(m)}">`).join('');
      say(i, `共 ${models.length} 个，点模型名输入框选择`, 'good');
    } catch (e) { say(i, e.message, 'bad'); }
  }),
  test: el => busy(el, async () => {
    sync(); const i = el.dataset.i; say(i, '正在让它认一张图…', '');
    try {
      const r = await api('/settings/test', { body: { profile: clean(D.profiles[i]) } });
      say(i, r.ok ? `可以用，${r.seconds} 秒认出了 ${r.expected}` : `能连上，但没认出图里的 ${r.expected}，它回答「${r.got}」。换一个支持看图的模型`, r.ok ? 'good' : 'bad');
    } catch (e) { say(i, e.message, 'bad'); }
  }),
};
