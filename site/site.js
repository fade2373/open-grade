// 首页的小复核台：和软件里一样，按数字就定分。内容全是演示卷，不联网。
const { items, t } = JSON.parse(document.getElementById('data').textContent), desk = document.querySelector('.desk'), $ = s => desk.querySelector(s);
let at = 0, done = false;
const el = (tag, text, cls = '') => Object.assign(document.createElement(tag), { textContent: text, className: cls });
function show() {
  const q = items[at], [x, y, w, h] = q.box, pct = n => n * 100 + '%';
  done = false; desk.className = 'desk';
  $('.pic img').src = q.img;
  Object.assign($('.hi').style, { left: pct(x - .01), top: pct(y - .04), width: pct(w + .02), height: pct(h + .08) });
  const [W, H] = q.size, e = $('ellipse');
  $('svg').setAttribute('viewBox', `0 0 ${W} ${H}`);
  for (const [k, v] of Object.entries({ cx: (x + w / 2) * W, cy: (y + h / 2) * H, rx: w * W / 2 + 26, ry: h * H / 2 + 20 })) e.setAttribute(k, v);
  Object.assign($('.off').style, { left: pct(Math.min(.86, x + w + .02)), top: pct(Math.min(.84, y + h - .02)) });
  [['a', q.a], ['b', q.b]].forEach(([k, [score, why]]) => { $(`.${k} i`).textContent = score === null ? '?' : score; $(`.${k} span`).textContent = why; });
  $('.keys').replaceChildren(el('p', t.ask), ...q.levels.map(n => { const b = el('button', n); b.onclick = () => set(n); b.setAttribute('aria-label', `${n} ${t.unit}`); return b; }));
}
function set(n) {
  const q = items[at], lost = q.max - n;
  if (done || !q.levels.includes(n)) return;
  done = true;
  $('.off').textContent = `${n ? '' : '×'}-${lost}`;
  desk.className = 'desk done' + (lost ? ' wrong' : '');
  const b = el('button', at === items.length - 1 ? t.again : t.next, 'next');
  b.onclick = () => { at = (at + 1) % items.length; show(); };
  $('.keys').replaceChildren(el('p', lost ? t.circled : t.full), b);
  if (desk.contains(document.activeElement) || document.activeElement === document.body) b.focus({ preventScroll: true });
}
addEventListener('keydown', e => { if (/^\d$/.test(e.key) && !e.metaKey && !e.ctrlKey && desk.getBoundingClientRect().bottom > 0) set(+e.key); });
show();
document.querySelectorAll('[data-copy]').forEach(b => b.onclick = async () => { const was = b.textContent; await navigator.clipboard.writeText(b.previousElementSibling.textContent.trim()); b.textContent = t.copied; setTimeout(() => b.textContent = was, 1600); });
