// 多语言。代码里直接写中文，用 tr`还有 ${n} 处` 包起来；译文在 lang/<语言>.json，键就是中文原文，{0} 是第一个变量。
// 加一种语言：复制 lang/en.json 翻译好，再在 LANGS 里加一行。
export const LANGS = { zh: '中文', en: 'English' };
const saved = localStorage.getItem('og:lang');
export const lang = LANGS[saved] ? saved : navigator.language.startsWith('zh') ? 'zh' : 'en';
const words = lang === 'zh' ? {} : await (await fetch(`lang/${lang}.json`)).json();
document.documentElement.lang = lang === 'zh' ? 'zh-CN' : lang;
export const setLang = v => { localStorage.setItem('og:lang', v); location.reload(); };
export const compact = n => new Intl.NumberFormat(lang, { notation: 'compact', maximumFractionDigits: 1 }).format(n);

const fill = (text, vars) => text.replace(/\{(\d+)\}/g, (_, i) => vars[i] ?? '');
let rules;
// 后台发来的整句话，里面已经填好了变量，要反过来认出是哪一句
function match(text) {
  rules ||= Object.keys(words).filter(k => /\{\d\}/.test(k) && /[\u4e00-\u9fff]/.test(k)).sort((a, b) => b.replace(/\{\d\}/g, '').length - a.replace(/\{\d\}/g, '').length)
    .map(k => [RegExp('^' + k.split(/\{\d\}/).map(s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('([^]*?)') + '$'), words[k]]);
  for (const [re, out] of rules) { const m = text.match(re); if (m) return fill(out, m.slice(1).map(x => tr(x))); }
  return text;
}
export function tr(text, ...vars) {
  if (Array.isArray(text)) { const key = text.reduce((a, s, i) => `${a}{${i - 1}}${s}`); return fill(words[key] ?? key, vars); }
  return !text || lang === 'zh' ? text : words[text] ?? (/[\u4e00-\u9fff]/.test(text) ? match(text) : text);
}
