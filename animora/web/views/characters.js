import { h, fill } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, empty, field, toast } from '../lib/ui.js';
import { options } from '../lib/options.js';
import { designer, portrait } from './person.js';

export function newOne(done) {
  const name = h('input', { maxlength: 40, placeholder: 'Name' }), what = h('input', { maxlength: 400, placeholder: 'an old lion, a clever fox, a girl' });
  return h('form.row', { onsubmit: (e) => e.preventDefault() }, h('div.grow', {}, field('New character', name)), h('div.grow', {}, field('What they are', what)), button('Design', async () => { if (!name.value.trim()) { toast('Give the character a name first.', { bad: true }); name.focus(); return; } await done(await post('/characters', { name: name.value, description: what.value })); name.value = ''; }, { cls: 'go' }));
}
export const face = (c, href, extra) => h('article.face', {}, h('a', { href }, portrait(c)), h('div.row.end', {}, h('h3', {}, h('a', { href }, c.name)), h('span.tag', { class: c.locked ? 'ok' : 'warn' }, c.locked ? 'Approved' : 'Draft')), c.description && h('p.soft', {}, c.description), extra);

export default async function list(go) {
  const { characters } = await get('/characters');
  return h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Characters'), newOne((c) => go(`/characters/${c.id}`))),
    characters.length ? h('div.grid', {}, characters.map((c) => face(c, `/characters/${c.id}`))) : empty('No characters yet', 'Name one above and the app designs a first look for you to change.'));
}
export async function one(id, go) {
  const box = h('div.stack.big');
  async function draw() {
    const [{ characters }, voices, o] = await Promise.all([get('/characters'), get('/voices'), options()]);
    const c = characters.find((x) => x.id === id);
    if (!c) { fill(box, empty('We could not find that character', 'It may have been deleted.', h('a.btn', { href: '/characters' }, 'All characters'))); return; }
    fill(box, h('div.row.end', {}, h('h1', {}, c.name), h('a.btn.quiet', { href: '/characters' }, 'All characters')), designer(c, characters, voices, o, { reload: draw, gone: () => go('/characters') }));
  }
  await draw();
  return box;
}
