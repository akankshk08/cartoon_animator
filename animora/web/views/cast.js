import { h, fill } from '../lib/dom.js';
import { get } from '../lib/api.js';
import { button, empty, load, select, toast } from '../lib/ui.js';
import { edit, flush, now, open } from '../lib/state.js';
import { face, newOne } from './characters.js';
import { saver, voicePanel } from './person.js';

export default async function cast() {
  const box = h('div.stack.big');
  async function join(c) { now.characters.push(c); edit((p) => { p.characters.push(c.id); }); await flush(); draw(); }
  async function draw() {
    await open(now.id, true);
    const [{ characters }, voices] = await Promise.all([get('/characters'), get('/voices')]);
    const p = now.project, spare = characters.filter((c) => !p.characters.includes(c.id));
    const used = new Set(p.scenes.flatMap((s) => s.beats.map((b) => b.character)));
    const checks = h('div');
    fill(box, h('h1', {}, 'Cast'),
      now.characters.length ? h('div.grid', {}, now.characters.map((c) => face(c, `/characters/${c.id}`, h('div.row', {}, h('a.btn.small', { href: `/characters/${c.id}` }, 'Open design'), button('Remove from film', async () => {
        if (used.has(c.id)) { toast(`${c.name} speaks or acts in this film. Remove those lines first.`, { bad: true }); return; }
        now.characters = now.characters.filter((x) => x.id !== c.id); edit((q) => { q.characters = q.characters.filter((x) => x !== c.id); for (const s of q.scenes) delete s.marks[c.id]; }); await flush(); draw();
      }, { cls: 'quiet small' }))))) : empty('Nobody is cast yet', 'Building scenes from your story adds its characters here. You can also add them yourself.'),
      h('div.two', {}, h('section.stack', {}, h('h2', {}, 'Voice studio'), now.characters.map((c) => h('details.sheet', {}, h('summary', {}, c.name, h('span.faint', {}, c.locked ? ' approved, unlock to change' : '')), voicePanel(c, voices, saver(c), p.output.language)))),
        h('div.stack', {}, h('section.sheet.stack', {}, h('h2', {}, 'Add to the film'), spare.length ? h('div.row', {}, h('div.grow', {}, select('From your library', [['', 'Choose a character'], ...spare.map((c) => [c.id, c.name])], '', (v) => { const c = spare.find((x) => x.id === v); if (c) join(c); }))) : null, newOne(join)),
          h('section.sheet.stack', {}, h('h2', {}, 'Consistency'), checks))));
    load(checks, 'Comparing designs', async () => {
      const { findings } = await get(`/projects/${now.id}/consistency`);
      return h('div.stack.tight', {}, findings.length ? findings.map((f) => h('p.tag', { class: { error: 'bad', warning: 'warn' }[f.level] || 'pencil' }, f.text)) : h('p.tag.ok', {}, 'All designs are approved, match the last film and are easy to tell apart.'));
    });
  }
  await draw();
  return box;
}
