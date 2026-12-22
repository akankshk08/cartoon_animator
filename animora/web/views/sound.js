import { h, s as svg, fill, clock, words } from '../lib/dom.js';
import { get } from '../lib/api.js';
import { load, select, slider } from '../lib/ui.js';
import { MUSIC } from '../lib/options.js';
import { edit, now } from '../lib/state.js';

const TRACKS = [['dialogue', 'Dialogue'], ['vocal', 'Laughs and gasps'], ['music', 'Music'], ['foley', 'Movement'], ['cartoon', 'Cartoon effects'], ['ambience', 'Background']];

export default async function sound() {
  const p = now.project, box = h('div'), m = p.output.mix;
  let stop = () => {};
  setTimeout(() => load(box, 'Reading the last mix', async () => {
    const { renders } = await get(`/projects/${p.id}/renders`);
    const r = renders[0];
    if (!r) return h('div.empty', {}, h('h2', {}, 'No mix yet'), h('p.soft', {}, 'Make a preview or the film first. The app then places every sound on this timeline.'), h('a.btn.go', { href: `/film/${p.id}/render` }, 'Go to Render'));
    const [t, rep] = await Promise.all([get(`/renders/${r.id}/files/timeline.json`), get(`/renders/${r.id}/files/report.json`)]);
    const W = Math.max(900, t.total * 34), L = 34, x = (s) => s / t.total * W;
    const v = h('video', { controls: true, src: `/api/renders/${r.id}/files/film.mp4`, preload: 'metadata' });
    const head = svg('line', { x1: 0, x2: 0, y1: 0, y2: TRACKS.length * L + 22, class: 'playhead' }), tip = h('p.faint', { role: 'status' }, 'Point at a sound to see what it is. Click anywhere to jump there.');
    const el = svg('svg', { viewBox: `0 0 ${W} ${TRACKS.length * L + 22}`, class: 'timeline', width: W, height: TRACKS.length * L + 22, role: 'img', 'aria-label': `${t.cues.length} sounds over ${clock(t.total)}`, onclick: (e) => { v.currentTime = (e.clientX - el.getBoundingClientRect().left) / el.getBoundingClientRect().width * t.total; } });
    for (let s = 0; s < t.total; s += 2) el.append(svg('line', { x1: x(s), x2: x(s), y1: 18, y2: TRACKS.length * L + 22, class: 'tick' }), svg('text', { x: x(s) + 3, y: 12, class: 'cap' }, `${s} s`));
    TRACKS.forEach(([k], i) => t.cues.filter((c) => c.track === k).forEach((c) => el.append(svg('rect', { x: x(Math.max(0, c.t)), y: 22 + i * L, width: Math.max(3, x(c.dur) - 1), height: L - 8, rx: 3, class: `cue ${k}`, onpointerenter: () => fill(tip, `${k === 'dialogue' ? 'Line' : words(c.sound)} at ${clock(c.t)}, ${c.dur.toFixed(2)} s`) }))));
    el.append(head);
    let on = true;
    (function tick() { if (!on) return; head.setAttribute('transform', `translate(${x(v.currentTime)},0)`); requestAnimationFrame(tick); })();
    stop = () => { on = false; v.pause(); };
    const a = rep.technical.audio;
    return h('div.stack', {}, h('div.sound', {}, v, h('dl.facts', {}, [['Loudness', `${a.loudness_lufs} LUFS (target -16)`], ['Highest peak', `${a.peak_dbfs} dB`], ['Dialogue above everything else', a.voice_over_bed_db === null ? 'No dialogue' : `${a.voice_over_bed_db} dB`], ['Music lowered under speech by', `${a.ducking_db} dB`]].map(([k, w]) => [h('dt', {}, k), h('dd', {}, w)]))),
      h('div.mix', {}, h('div.names', {}, TRACKS.map(([k, n]) => h('div', {}, h('span', {}, n), r.stems && h('a', { href: `/api/renders/${r.id}/stems/${k}.wav`, download: `${k}.wav`, 'aria-label': `Download the ${n} track` }, 'WAV')))), h('div.scroll', {}, el)), tip, r.stems && h('div.row', {}, h('span.soft', {}, 'Finished stems, with the balance of the film:'), [['dialogue', 'Dialogue'], ['sfx', 'Effects'], ['ambience', 'Background'], ['music', 'Music']].map(([k, n]) => h('a.btn.quiet.small', { href: `/api/renders/${r.id}/stems/stem_${k}.wav`, download: `${k}.wav` }, n))), !r.stems && h('p.faint', {}, 'This example came without its separate sound tracks. Your own renders have them as WAV files.'));
  }));
  const pct = (v) => `${Math.round(v * 100)}%`;
  return { leave: () => stop(), node: h('div.stack.big', {}, h('h1', {}, 'Sound'), box, h('section.stack', {}, h('h2', {}, 'Levels'), h('p.soft', {}, 'Changes apply to the next render. Pictures that did not change are reused, so a new mix takes less than a minute.'),
    h('div.fields.wide', {}, TRACKS.map(([k, n]) => slider(n, m[k], [0, 2, .05], (v) => edit(() => { m[k] = v; }), { show: pct }))), h('div.fields', {}, select('Music', Object.entries(MUSIC), p.output.music, (v) => edit(() => { p.output.music = v; })))), h('p.faint', {}, 'All music and effects are synthesised by the app, so they are yours to use. No sample libraries are involved.')) };
}
