import { h } from '../lib/dom.js';
import { get } from '../lib/api.js';

export default async function about() {
  const m = await get('/licences');
  const part = (t, ...p) => h('section.stack.tight', {}, h('h2', {}, t), p.map((x) => h('p.soft', {}, x)));
  return h('div.stack.big', {}, h('h1', {}, 'Licences and privacy'),
    part('Privacy', 'Animora Studio runs on this computer and answers only this computer. It has no account, no tracking and no analytics. Stories, voices, pictures and films stay in the data folder.',
      'Two things leave the computer, and only when you choose them. Writing with Claude Code sends your idea to Anthropic. A ComfyUI address on another computer receives the shot you ask it to generate.'),
    part('Your films', 'You own your stories, characters and films. You are responsible for having the rights to pictures, voices and texts that you add. Do not use a person\'s voice without their agreement.', 'The app is provided as it is, without a guarantee. This page is general information and not legal advice; have a lawyer check important releases.'),
    h('section.stack', {}, h('h2', {}, 'Software and models'), h('p.soft', {}, `Checked on ${m.checked}. ${m.note}`), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Component', 'Licence', 'Commercial films', 'Note'].map((x) => h('th', {}, x)))), h('tbody', {}, m.components.map((c) => h('tr', {}, h('td', {}, h('b', {}, c.name), h('div.faint', {}, c.used_by.length ? c.kind : 'not used by the app')), h('td.soft', {}, c.licence), h('td', {}, h('span.tag', { class: c.commercial === 'unverified' ? 'bad' : 'ok' }, c.commercial === 'unverified' ? 'Not verified' : 'Allowed')), h('td.soft', {}, c.obligation || c.attribution || ''))))))));
}
