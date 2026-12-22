import { h, fill, clock, when } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { ask, button, load, toast } from '../lib/ui.js';
import { now } from '../lib/state.js';

const FILES = [['film.mp4', 'Film (MP4)'], ['film.srt', 'Subtitles (SRT)'], ['thumbnail.jpg', 'Thumbnail (JPG)'], ['credits.txt', 'Credits and licences'], ['project.json', 'Project data (JSON)'], ['report.json', 'Quality report (JSON)']];

export default async function exporting() {
  const p = now.project, box = h('div'), legal = h('div');
  setTimeout(() => {
    load(box, 'Looking for films', async () => {
      const { renders } = await get(`/projects/${p.id}/renders`);
      if (!renders.length) return h('div.empty', {}, h('h2', {}, 'No film to export'), h('p.soft', {}, 'Render the film first.'), h('a.btn.go', { href: `/film/${p.id}/render` }, 'Go to Render'));
      return h('div.stack', {}, renders.map((r) => h('article.sheet.export', {}, h('img', { src: `/api/renders/${r.id}/files/thumbnail.jpg`, alt: '', loading: 'lazy' }), h('div.stack', {}, h('div.row.end', {}, h('h3', {}, `${r.kind === 'film' ? 'Film' : 'Preview'}, ${when(r.created_at)}`), h('span.tag', { class: r.status === 'passed' ? 'ok' : 'warn' }, r.status === 'passed' ? 'Checks passed' : 'Needs review')), h('span.faint', {}, `${clock(r.summary.duration_s)}, ${r.summary.native_resolution.join(' x ')}, ${r.summary.fps} fps, ${(r.summary.bytes / 1e6).toFixed(1)} MB`),
        h('div.row', {}, FILES.map(([f, n], i) => h('a.btn.small', { href: `/api/renders/${r.id}/files/${f}?download=true`, download: '', class: i ? '' : 'go' }, n))),
        h('div.row', {}, button('Show in folder', async () => { await post(`/renders/${r.id}/reveal`); }, { cls: 'quiet small' }), button('Save every frame as PNG', async () => { const d = await post(`/renders/${r.id}/frames`); toast(`${d.count} frames are in ${d.folder}`); }, { cls: 'quiet small', title: 'For touch-up by hand in OpenToonz or another program' }))))));
    });
    load(legal, 'Checking licences', async () => {
      const d = await get(`/projects/${p.id}/licences`);
      return h('div.stack', {}, h('span.tag', { class: d.commercial_ready ? 'ok' : 'bad' }, d.commercial_ready ? 'Nothing blocks commercial use' : 'Commercial export is blocked'), d.blockers.length > 0 && h('ul', {}, d.blockers.map((b) => h('li', {}, b))), h('p.soft', {}, d.audio), h('details', {}, h('summary', {}, `${d.components.length} components used`), h('ul.plain', {}, d.components.map((c) => h('li', {}, h('b', {}, c.name), ` ${c.licence}`)))), h('p.faint', {}, 'This is an inventory, not legal advice.'));
    });
  });
  return h('div.stack.big', {}, h('h1', {}, 'Export'), h('div.two', {}, box, h('div.stack', {}, h('section.sheet.stack', {}, h('h2', {}, 'Licences'), legal),
    h('section.sheet.stack', {}, h('h2', {}, 'Other tools'), h('p.soft', {}, 'A plain-text brief of the story, for your own Lemo-Opuscar installation or an editor.'), h('a.btn', { href: `/api/projects/${p.id}/brief.md`, download: 'brief.md' }, 'Download brief')),
    h('section.sheet.stack', {}, h('h2', {}, 'Disk space'), h('p.soft', {}, 'Rendered shots are kept so that small changes are quick. Finished films stay when you clear them.'), button('Clear rendered shots', async () => { if (await ask('Clear the rendered shots?', 'The next render of this film starts from zero.', 'Clear')) { const d = await post(`/projects/${p.id}/clean`); toast(`${d.freed_mb} MB freed.`); } })))));
}
