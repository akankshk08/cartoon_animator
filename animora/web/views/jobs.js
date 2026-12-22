// One render job with live progress, shared by the Render page and the queue.
import { h, fill, span, when, words } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, meter, oops } from '../lib/ui.js';

const KIND = { film: 'Film', preview: 'Preview', still: 'Single frame', take: 'Generated take' };
const LOOK = { queued: ['pencil', 'Waiting'], running: ['run', 'Rendering'], done: ['ok', 'Finished'], failed: ['bad', 'Stopped'], cancelled: ['', 'Cancelled'], interrupted: ['warn', 'Paused'] };
export const live = (j) => ['queued', 'running'].includes(j.status);

export function card(j, changed, title) {
  const [cls, name] = LOOK[j.status], took = j.finished_at && j.started_at ? j.finished_at - j.started_at : null;
  return h('article.sheet.stack.tight', {}, h('div.row.end', {}, h('div.row', {}, title && h('a', { href: `/film/${j.project_id}/render` }, h('b', {}, j.title)), h('b', {}, KIND[j.kind]), h('span.tag', { class: cls }, j.status === 'done' && j.result?.status === 'needs_review' ? 'Finished, needs review' : name)),
    h('div.row', {}, h('span.faint', {}, live(j) && j.eta ? `about ${span(j.eta)} left` : took ? `took ${span(took)}` : when(j.created_at)), live(j) && ['film', 'preview'].includes(j.kind) && !['Stopping', 'Pausing'].includes(j.stage) && button('Pause', async () => { await post(`/jobs/${j.id}/pause`); changed(); }, { cls: 'small' }), live(j) && button('Cancel', async () => { await post(`/jobs/${j.id}/cancel`); changed(); }, { cls: 'small' }), ['failed', 'cancelled', 'interrupted'].includes(j.status) && button('Resume', async () => { await post(`/jobs/${j.id}/resume`); changed(); }, { cls: 'small' }))),
  live(j) && [meter(j.fraction), h('span.faint', {}, j.stage)], j.error && h('p.note.bad', {}, j.error), j.log.length > 0 && h('details', {}, h('summary.faint', {}, 'Log'), h('pre.log', { tabindex: 0 }, j.log.slice(-40).join('\n'))));
}
// Calls draw(jobs) now and again while something is running. Returns a function that stops it.
export function watch(path, draw) {
  let on = true, t = null, last = '';
  async function tick() {
    try {
      const { jobs } = await get(path);
      if (!on) return;
      const mark = JSON.stringify(jobs);
      if (mark !== last) { last = mark; await draw(jobs); }
      t = setTimeout(tick, jobs.some(live) ? 1000 : 4000);
    } catch (e) { if (on) { if (last !== 'x') oops(e); last = 'x'; t = setTimeout(tick, 6000); } }
  }
  tick();
  return { stop: () => { on = false; clearTimeout(t); }, now: () => { clearTimeout(t); tick(); } };
}
