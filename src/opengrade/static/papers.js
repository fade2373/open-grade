import { $, $$, esc, api, toast, ask, pick, formOf, busy, dialog, fail, S, load, url, nameOf } from './core.js';
let only = false;
const redraw = async () => { await load(); render($('#view')); document.dispatchEvent(new Event('og:top')); };
const off = p => p.pages.some(g => !g.ok && !g.checked);

export function render(el) {
  const x = S.x, n = x.template.pages.length, job = x.job?.kind === 'scan' && x.job.state === 'running' ? x.job : null;
  const unnamed = x.papers.filter(p => !p.student_id), bad = x.papers.filter(off), used = new Set(x.papers.map(p => p.student_id));
  const absent = x.students.filter(s => !used.has(s.id));
  el.innerHTML = `<div class="wrap"><div class="head"><div><h1>试卷</h1><p>${x.papers.length ? `${x.papers.length} 份试卷，名单 ${x.students.length} 人${unnamed.length ? `，<b class="warn">${unnamed.length} 份没对上姓名</b>` : ''}${bad.length ? `，<b class="warn">${bad.length} 份没对准</b>` : ''}` : '导入学生名单和扫描件，两件事先后都行。'}</p></div>
      <div class="row"><button data-act="roster">${x.students.length ? '改名单' : '导入名单'}</button><button class="${x.papers.length ? '' : 'primary'}" data-act="scan" ${n && !job ? '' : 'disabled'} title="${n ? '' : '先上传答题卡'}">导入扫描件</button></div></div>
    <div id="job">${jobBar(job)}</div>
    ${!n ? `<div class="empty line"><h2>先上传空白答题卡</h2><p>扫描件要和它对齐，才能自动切题。</p><a class="btn primary" href="#/e/${S.id}/sheet">去上传</a></div>` : !x.papers.length ? (job ? '' : `<button class="drop" data-act="scan"><b>选择扫描件</b><span>PDF、图片或压缩包，每份 ${n} 页</span><span class="hint">扫描时别裁掉页边。手机拍的也行，尽量拍平、拍全</span></button>`)
      : `<div class="bar2">${unnamed.length && absent.length ? `<button data-act="order">按名单顺序对上</button><span class="hint">试卷按学号排好再扫的，用这个最快</span>` : ''}${unnamed.length || bad.length ? `<label class="check"><input type="checkbox" id="only" ${only ? 'checked' : ''}>只看有问题的</label>` : ''}
          <span class="grow"></span>${absent.length && !unnamed.length ? `<span class="hint">没有试卷：${esc(absent.slice(0, 8).map(s => s.name).join('、'))}${absent.length > 8 ? '…' : ''}</span>` : ''}</div>
        <datalist id="names">${absent.map(s => `<option value="${esc(s.name)}">${esc(s.id)} ${esc(s.class_name)}</option>`).join('')}</datalist>
        <div class="papers">${x.papers.filter(p => !only || !p.student_id || off(p)).map(card).join('')}</div>`}</div>`;
  const box = $('#only');
  if (box) box.onchange = () => { only = box.checked; render(el); };
  $$('[data-name]').forEach(i => i.onchange = () => assign(i.dataset.name, i.value.trim()).catch(e => { fail(e); i.value = nameOf(x.papers.find(p => p.id === i.dataset.name)); }));
}
function card(p) {
  const mask = S.x.template.masks.length;
  return `<article class="card paperc ${p.student_id ? '' : 'todo'}"><button class="shot" data-act="open" data-id="${p.id}" title="看整页"><img loading="lazy" alt="${p.id}" src="/api/exams/${S.id}/papers/${p.id}/${mask ? `crop.jpg?q=&name=true&w=560&k=${p.pages[0].key}` : `page/0.jpg?w=400&k=${p.pages[0].key}`}"></button>
    <div class="row"><small>${p.id}</small><input data-name="${p.id}" list="names" value="${esc(nameOf(p))}" placeholder="填姓名或学号" aria-label="${p.id} 的学生"></div>${off(p) ? `<button class="tag warn" data-act="open" data-id="${p.id}">没对准，点开看看</button>` : ''}</article>`;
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
const jobBar = j => j ? `<div class="card pad progress"><b>${esc(j.phase || '准备中')}</b><div class="bar"><i style="width:${j.total ? j.done / j.total * 100 : 0}%"></i></div><span>${j.done} / ${j.total} 页</span><button data-act="stop">停止</button></div>` : '';
export function onJob(j) { if ($('#job')) $('#job').innerHTML = jobBar(j?.kind === 'scan' && j.state === 'running' ? j : null); }

function rosterDialog(rows) {
  const d = dialog(`<h2>学生名单</h2><p class="hint">每行一人：学号，姓名，班级。可以从 Excel 直接复制过来，只写姓名也行。</p><textarea id="rosterText" rows="14" spellcheck="false" placeholder="01&#9;张三&#9;九（1）班">${esc(rows.map(s => [s.id, s.name, s.class_name].join('\t')).join('\n'))}</textarea>
    <footer><button id="rosterFile">从文件导入</button><span class="grow"></span><button data-close>取消</button><button class="primary" id="rosterSave">保存</button></footer>`, 'small');
  const parse = f => api('/roster/parse', { form: formOf([f], {}, 'file') }).then(r => r.students);
  $('#rosterFile').onclick = e => busy(e.target, async () => { const [f] = await pick('.xlsx,.csv,.txt'); if (f) rosterDialog(await parse(f)); });
  $('#rosterSave').onclick = e => busy(e.target, async () => { const text = $('#rosterText').value; const students = text.trim() ? await parse(new File([text], 'roster.txt')) : []; await api(url('/students'), { method: 'PUT', body: { students } }); d.close(); await redraw(); toast(`名单共 ${students.length} 人`, 'good'); });
}
export const actions = {
  roster: () => rosterDialog(S.x.students),
  async scan() {
    const files = await pick('.pdf,image/*,.zip', true), n = S.x.template.pages.length;
    if (!files.length) return;
    const go = async order => { await api(url('/scans'), { form: formOf(files, { order }) }); await redraw(); document.dispatchEvent(new Event('og:watch')); };
    if (n !== 2) return go('sequential');
    const d = dialog(`<h2>这叠卷子是怎么扫的？</h2><form><label class="opt"><input type="radio" name="o" value="sequential" checked><span><b>双面扫描</b>正、反、正、反依次排列</span></label><label class="opt"><input type="radio" name="o" value="stacked"><span><b>先扫全部正面，再扫全部反面</b>反面顺序和正面一样</span></label>
      <label class="opt"><input type="radio" name="o" value="stacked-reverse"><span><b>先扫正面，整叠翻过来再扫</b>反面顺序是倒着的</span></label><footer><button type="button" data-close>取消</button><button class="primary">开始导入</button></footer></form>`, 'small');
    $('form', d).onsubmit = e => { e.preventDefault(); const o = new FormData(e.target).get('o'); busy(e.submitter, async () => { await go(o); d.close(); }); };
  },
  stop: () => api(url('/job'), { method: 'DELETE' }),
  async order() {
    const used = new Set(S.x.papers.map(p => p.student_id)), free = S.x.students.filter(s => !used.has(s.id)), todo = S.x.papers.filter(p => !p.student_id), n = Math.min(free.length, todo.length);
    if (!await ask('按顺序对上？', `${n} 份试卷会依次对给 ${free[0].name} 到 ${free[n - 1].name}。${free.length !== todo.length ? `\n\n注意：还没对上的试卷有 ${todo.length} 份，学生有 ${free.length} 人，数目不一样，中间有缺考就会错位。` : ''}\n\n对上之后，请对照卷面姓名核对一遍。`, '对上')) return;
    await api(url('/assign'), { body: { mapping: Object.fromEntries(todo.slice(0, n).map((p, i) => [p.id, free[i].id])) } });
    await redraw();
  },
  open(el) {
    const p = S.x.papers.find(a => a.id === el.dataset.id);
    const d = dialog(`<div class="head2"><h2>${p.id} ${esc(nameOf(p))}</h2><button data-close class="icon" aria-label="关闭">×</button></div>${off(p) ? `<p class="warn">${esc(p.pages.find(g => !g.ok).note)}。请看题目位置是否正确。</p>` : ''}
      <div class="pages">${p.pages.map((g, i) => `<figure><img src="/api/exams/${S.id}/papers/${p.id}/page/${i}.jpg?w=1100&k=${g.key}" alt="第 ${i + 1} 页"><figcaption>第 ${i + 1} 页</figcaption></figure>`).join('')}</div>
      <footer><button class="danger" id="pDel">删除这份</button><span class="grow"></span>${p.pages.length === 2 ? '<button id="pSwap">正反面对调</button>' : ''}${off(p) ? '<button class="primary" id="pOk">位置没问题</button>' : ''}</footer>`, 'wide');
    const act = (id, fn) => { const b = $('#' + id); if (b) b.onclick = () => busy(b, async () => { if (await fn() === false) return; d.close(); await redraw(); }); };
    act('pSwap', () => api(url(`/papers/${p.id}/swap`), { method: 'POST' }));
    act('pOk', () => api(url(`/papers/${p.id}/checked`), { method: 'POST' }));
    act('pDel', async () => { if (!await ask('删除这份试卷？', `${p.id} 的图片配对和 AI 判读会一起删掉。`, '删除', true)) return false; await api(url(`/papers/${p.id}`), { method: 'DELETE' }); });
  },
};
