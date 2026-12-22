import { h, fill, clock, words } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, empty, load } from '../lib/ui.js';
import { flush, nameOf, now } from '../lib/state.js';

export const frameUrl = (id, key, at = .5, w = 640) => `/api/projects/${now.id}/shots/${id}/frame.jpg?at=${at}&width=${w}&k=${key}`;

export default async function board(go) {
  const box = h('div');
  const p = now.project;
  await flush();
  const head = h('div.row.end', {}, h('h1', {}, 'Storyboard'), h('div.row', {}, button('Make a preview film', async () => { await flush(); await post(`/projects/${p.id}/jobs`, { kind: 'preview' }); go(`/film/${p.id}/render`); }, { cls: 'go', disabled: !p.scenes.length })));
  if (!p.scenes.some((s) => s.beats.length)) return h('div.stack.big', {}, head, empty('Nothing to draw yet', 'Build scenes from your story and the shots appear here.', h('a.btn.go', { href: `/film/${p.id}/story` }, 'Go to Story')));
  setTimeout(() => load(box, 'Performing the script to time every shot. The first time takes about ten seconds.', async () => {
    const d = await get(`/projects/${p.id}/storyboard`);
    const groups = Object.groupBy ? Object.groupBy(d.shots, (x) => x.scene) : d.shots.reduce((a, x) => ((a[x.scene] ||= []).push(x), a), {});
    let n = 0;
    return h('div.stack.big', {}, h('p.soft', {}, `${clock(d.total)} in total. ${p.mode === '2d' ? 'These drawings match the final picture.' : 'These drawings show staging and camera. Open a shot to render a frame in the final 3D look.'}`),
      d.problems.length > 0 && h('details.note.warn', {}, h('summary', {}, `${d.problems.length} ${d.problems.length === 1 ? 'thing' : 'things'} to check`), h('ul', {}, d.problems.map((x) => h('li', {}, x.detail)))),
      Object.values(groups).map((list) => h('section.stack', {}, h('h2', {}, list[0].scene_title), h('div.strip', {}, list.filter((x) => x.seconds).map((x) => h('a.shot', { href: `/film/${p.id}/camera?shot=${x.shot.id}`, class: p.output.aspect === '9:16' ? 'tall' : '' },
        h('img', { src: x.still ? `/api/projects/${p.id}/stills/${x.still}.png` : frameUrl(x.shot.id, d.key), alt: `Shot ${n + 1}: ${words(x.shot.type)} of ${nameOf(x.shot.subject)}`, loading: 'lazy' }),
        h('div.row.end', {}, h('b', {}, `${++n}. ${words(x.shot.type)}`), h('span.faint.num', {}, `${x.seconds.toFixed(1)} s`)), h('span.faint', {}, x.shot.note || words(x.shot.move))))))));
  }));
  return h('div.stack.big', {}, head, box);
}
