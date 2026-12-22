import { h, fill } from './dom.js';

export function toast(text, { bad = false, action, run } = {}) {
  const box = document.getElementById('toasts');
  const t = h('div.toast', { class: bad ? 'bad' : '' }, h('span', {}, text), action && h('button.small', { onclick: () => { t.remove(); run(); } }, action), h('button.quiet.small', { 'aria-label': 'Dismiss', onclick: () => t.remove() }, 'Close'));
  box.append(t);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(() => t.remove(), bad || action ? 14000 : 4500);
}
export const oops = (e) => { if (!(e?.status)) console.error(e); toast(e?.message || 'Something went wrong.', { bad: true }); };

// A button that shows it is working and cannot be pressed twice.
export function button(label, run, { cls = '', title, disabled } = {}) {
  const b = h('button', { class: cls, title, disabled, type: 'button', onclick: async () => {
    const keep = [...b.childNodes];
    b.disabled = true;
    const wait = setTimeout(() => fill(b, h('span.spin'), label), 180);
    try { await run(b); } catch (e) { oops(e); } finally { clearTimeout(wait); fill(b, ...keep); b.disabled = !!disabled; }
  } }, label);
  return b;
}
export function ask(title, text, yes = 'Continue', danger = false) {
  return new Promise((done) => {
    const d = h('dialog', { onclose: () => { done(d.returnValue === 'yes'); d.remove(); } },
      h('form.stack', { method: 'dialog' }, h('h2', {}, title), h('p.soft', {}, text), h('div.row.end', {}, h('button.quiet', { value: 'no' }, 'Keep it as it is'), h('button', { value: 'yes', class: danger ? 'danger' : 'go' }, yes))));
    document.body.append(d);
    d.showModal();
  });
}
export const field = (label, input, extra) => h('label.f', {}, h('span', {}, label, extra), input);
export function select(label, options, value, change, opts = {}) {
  const list = options.map((o) => (Array.isArray(o) ? o : [o, String(o).replaceAll('_', ' ')]));
  const el = h('select', { value, disabled: opts.disabled, onchange: () => change(typeof value === 'number' ? Number(el.value) : el.value) }, list.map(([v, t]) => h('option', { value: v }, t)));
  el.value = value;
  return label ? field(label, el) : (el.setAttribute('aria-label', opts.name || ''), el);
}
export function slider(label, value, [min, max, step], change, { show = (v) => v, disabled } = {}) {
  const out = h('b.num', {}, show(value));
  const el = h('input', { type: 'range', min, max, step, disabled, oninput: () => fill(out, show(Number(el.value))), onchange: () => change(Number(el.value)) });
  el.value = value;
  return field(label, el, out);
}
export function text(label, value, change, { area, rows = 3, max = 200, disabled, placeholder, readOnly } = {}) {
  const el = h(area ? 'textarea' : 'input', { maxlength: max, rows: area ? rows : null, disabled, readOnly, placeholder, onchange: () => change(el.value) });
  el.value = value ?? '';
  return label ? field(label, el) : el;
}
export function check(label, value, change, { disabled } = {}) {
  const el = h('input', { type: 'checkbox', checked: value, disabled, onchange: () => change(el.checked) });
  return h('label.check', {}, el, h('span', {}, label));
}
export function pick(accept, use) {
  const el = h('input', { type: 'file', accept, onchange: () => { if (el.files[0]) Promise.resolve(use(el.files[0])).catch(oops); } });
  el.click();
}
export const loading = (label) => h('div.stack', { role: 'status' }, h('p.soft', {}, h('span.spin'), ' ', label), h('div.skeleton', { style: { height: '120px' } }));
export const empty = (title, line, ...acts) => h('div.empty', {}, h('h2', {}, title), h('p.soft', {}, line), acts.length ? h('div.row', {}, acts) : null);
export const failed = (e, retry) => h('div.empty', {}, h('h2', {}, 'This did not load'), h('p.soft', {}, e.message), h('button', { onclick: retry }, 'Try again'));
// Loads something into a box, with waiting, error and retry states.
export async function load(box, label, job) {
  fill(box, loading(label));
  try { const el = await job(); if (box.isConnected) fill(box, el); }
  catch (e) { if (!e.status) console.error(e); if (box.isConnected) fill(box, failed(e, () => load(box, label, job))); }
}
export function play(blob) {
  const a = new Audio(URL.createObjectURL(blob));
  a.onended = () => URL.revokeObjectURL(a.src);
  return a.play();
}
export const meter = (v, cls = '') => h('div.bar', { class: cls, role: 'progressbar', 'aria-valuenow': Math.round(v * 100), 'aria-valuemin': 0, 'aria-valuemax': 100 }, h('i', { style: { width: `${Math.min(100, Math.max(0, v * 100))}%` } }));
