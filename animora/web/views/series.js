import { h, fill } from '../lib/dom.js';
import { get, post, put } from '../lib/api.js';
import { follow } from '../lib/draft.js';
import { button, empty, select, text, toast } from '../lib/ui.js';

export default async function list(go) {
  const { series } = await get('/series'), name = h('input', { maxlength: 120, placeholder: 'Name of the series', 'aria-label': 'Name of the series' });
  return h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Series'), h('div.row', {}, name, button('New series', async () => { if (!name.value.trim()) { name.focus(); return; } const d = await post('/series', { name: name.value }); go(`/series/${d.series.id}`); }, { cls: 'go' }))),
    h('p.soft', {}, 'A series keeps its world, its season plan and what happened in every finished episode. New episodes are written with that in mind.'),
    series.length ? h('ul.plain', {}, series.map((s) => h('li', {}, h('a', { href: `/series/${s.id}` }, h('b', {}, s.name)), h('span.faint', {}, ` ${s.episodes} ${s.episodes === 1 ? 'episode' : 'episodes'} remembered`)))) : empty('No series yet', 'Name one above, or set a film to "Episode in a series" on its Story page.'));
}

export async function one(id) {
  const box = h('div.stack.big'), { writers } = await get('/capabilities'), ready = writers.filter((w) => w.ready && w.id !== 'outline');
  let { series: s, revision } = await get(`/series/${id}`), season = 1, count = 6, engine = ready[0]?.id;
  async function save() { const d = await put(`/series/${id}`, { revision, series: s }); s = d.series; revision = d.revision; toast('Saved.'); draw(); }
  const wait = h('div.stack.tight');
  function draw() {
    const area = (label, key, max) => text(label, s[key], (v) => { s[key] = v; }, { area: true, rows: 3, max });
    const num = (label, v, max, set) => h('label.f', {}, h('span', {}, label), h('input', { type: 'number', min: 1, max, value: v, onchange: (e) => set(Math.max(1, Math.min(max, Number(e.target.value) || 1))) }));
    fill(box, h('div.row.end', {}, h('h1', {}, s.name), button('Save series', save, { cls: 'go' })),
      h('section.stack', {}, h('h2', {}, 'The world'), area('What it is about', 'premise', 2000), area('Tone', 'tone', 400), area('What is always true', 'rules', 2000)),
      h('section.stack', {}, h('h2', {}, 'Season plan'), ready.length ? h('div.row', {}, num('Season', season, 99, (v) => { season = v; }), num('Episodes', count, 24, (v) => { count = Math.max(2, v); }), select('Writer', ready.map((w) => [w.id, w.name]), engine, (v) => { engine = v; }), button('Propose a season', async () => { await save(); const d = await follow(`/series/${id}`, await post(`/series/${id}/plan`, { season, episodes: count, engine }), wait); if (d) { s = d; draw(); toast('This is a proposal. Change it, then press Save series.'); } })) : h('p.note', {}, 'Planning a season needs a local story model. See "This computer" for how to add one, or write the plan yourself below.'), wait,
        s.plan.map((e) => h('div.sheet.stack.tight', {}, h('div.row.end', {}, h('b', {}, `Season ${e.season}, episode ${e.episode}`), button('Remove', () => { s.plan = s.plan.filter((x) => x !== e); draw(); }, { cls: 'quiet small' })), text('Title', e.title, (v) => { e.title = v; }, { max: 120 }), text('What happens', e.logline, (v) => { e.logline = v; }, { area: true, rows: 2, max: 600 }))),
        button('Add an episode', () => { const last = s.plan.at(-1); s.plan.push({ season: last?.season ?? 1, episode: (last?.episode ?? 0) + 1, title: '', logline: '' }); draw(); }, { cls: 'small' })),
      h('section.stack', {}, h('h2', {}, 'What happened so far'), s.memory.length ? s.memory.map((m) => h('div.sheet.stack.tight', {}, h('b', {}, `Season ${m.season}, episode ${m.episode}: ${m.title}`), text('Summary', m.summary, (v) => { m.summary = v; }, { area: true, rows: 3, max: 2000 }), text('Still open, one per line', m.threads.join('\n'), (v) => { m.threads = v.split('\n').map((x) => x.trim()).filter(Boolean).slice(0, 12); }, { area: true, rows: 2, max: 2000 }))) : h('p.soft', {}, 'Nothing yet. Every finished episode adds its events here, and you can correct them.')));
  }
  draw();
  return box;
}
