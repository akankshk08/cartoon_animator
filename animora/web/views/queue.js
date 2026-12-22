import { h, fill } from '../lib/dom.js';
import { empty } from '../lib/ui.js';
import { card, watch } from './jobs.js';

export default async function queue() {
  const box = h('div.stack');
  const w = watch('/jobs?limit=40', (jobs) => fill(box, jobs.length ? jobs.map((j) => card(j, () => w.now(), true)) : empty('The queue is empty', 'Renders appear here. One runs at a time, so your computer keeps enough memory.')));
  return { node: h('div.stack.big', {}, h('h1', {}, 'Queue'), h('p.soft', {}, 'You can close the app during a render. It continues from the last finished frame when you open it again.'), box), leave: () => w.stop() };
}
