import { h, fill, clock, span, when, words } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, empty, load, select } from '../lib/ui.js';
import { flush, now } from '../lib/state.js';

const facts = (rows) => h('dl.facts', {}, rows.filter((r) => r && r[1] !== null && r[1] !== undefined).map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));

export default async function report(go) {
  const p = now.project, box = h('div'), { renders } = await get(`/projects/${p.id}/renders`);
  if (!renders.length) return h('div.stack.big', {}, h('h1', {}, 'Quality report'), empty('Nothing to inspect yet', 'Every film and preview is checked frame by frame. The results appear here.', h('a.btn.go', { href: `/film/${p.id}/render` }, 'Go to Render')));
  const show = (id) => load(box, 'Opening the report', async () => {
    const r = await get(`/renders/${id}/files/report.json`), t = r.technical, f = r.performance, bad = [...t.errors, ...t.warnings];
    const shots = new Map(r.timeline.flatMap((s) => s.shots.map((x) => [x.id, x])));
    const redo = [...new Set(bad.map((x) => x.where).filter((x) => shots.has(x)))];
    return h('div.stack.big', {}, h('p.verdict', {}, h('span.tag', { class: r.status === 'passed' ? 'ok' : 'bad' }, r.status === 'passed' ? 'Passed every blocking check' : `${t.errors.length} ${t.errors.length === 1 ? 'problem' : 'problems'} could not be repaired automatically`)),
      h('section.stack', {}, h('h2', {}, 'Found by the inspector'), bad.length ? h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Where', 'What', 'Weight'].map((x) => h('th', {}, x)))), h('tbody', {}, bad.map((x) => h('tr', {}, h('td', {}, shots.has(x.where) ? h('a', { href: `/film/${p.id}/camera?shot=${x.where}` }, `Shot at ${clock(shots.get(x.where).start)}`) : words(x.where)), h('td', {}, x.detail), h('td', {}, h('span.tag', { class: x.level === 'error' ? 'bad' : 'warn' }, x.level === 'error' ? 'Must fix' : 'Look at it'))))))) : h('p.soft', {}, 'Nothing. No blank, frozen or damaged frames, no missing lines, and nobody out of frame.'),
        redo.length > 0 && button(`Render ${redo.length === 1 ? 'this shot' : `these ${redo.length} shots`} again`, async () => { await flush(); await post(`/projects/${p.id}/jobs`, { kind: renders.find((x) => x.id === id).kind, force: redo }); go(`/film/${p.id}/render`); })),
      h('section.stack', {}, h('h2', {}, `Automatic corrections: ${r.correction_count}`), r.corrections.length ? h('ul.plain', {}, r.corrections.map((c) => h('li', {}, `${c.problem} `, h('span.faint', {}, `${c.action}, try ${c.attempt}`)))) : h('p.soft', {}, 'None were needed.')),
      h('div.two', {}, h('section.stack', {}, h('h2', {}, 'Lip sync by line'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Line', 'Method', 'Follows loudness', 'Closed mouths'].map((x) => h('th', {}, x)))), h('tbody', {}, Object.entries(t.speech).map(([k, v]) => h('tr', {}, h('td', {}, p.scenes.flatMap((s) => s.beats).find((b) => b.id === k)?.text ?? k), h('td', {}, { 'phoneme-timings': 'Speech sounds from the voice model', rhubarb: 'Rhubarb with the text', 'rhubarb-phonetic': 'Rhubarb, sound only', 'audio-analysis': 'Loudness only' }[v.engine] ?? v.engine), h('td.num', {}, v.energy_match.toFixed(2)), h('td.num', {}, v.mouth_closures)))))), h('p.faint', {}, '"Follows loudness" is a rough guide only, because loud sounds such as "ee" have a small mouth. Lines timed from speech sounds are accurate even when this number is low.')),
        h('div.stack.big', {}, h('section.stack', {}, h('h2', {}, 'Sound'), facts([['Loudness', `${t.audio.loudness_lufs} LUFS`], ['Highest peak', `${t.audio.peak_dbfs} dB`], ['Dialogue above the rest', t.audio.voice_over_bed_db === null ? null : `${t.audio.voice_over_bed_db} dB`]])),
          h('section.stack', {}, h('h2', {}, 'Movement'), Object.entries(t.motion).flatMap(([, m]) => Object.entries(m)).filter(([, v]) => v.max_speed_m_s !== undefined).map(([n, v]) => facts([[n, `foot slide ${v.max_foot_slide_mm} mm, top speed ${v.max_speed_m_s} m/s`]]))),
          h('section.stack', {}, h('h2', {}, 'Performance'), facts([['Length', clock(r.duration_s)], ['Picture', `${r.native_resolution.join(' x ')} at ${r.fps} fps, not enlarged`], ['Rendered on', f.device], ['Total time', span(f.total_s)], ['Per 3D frame', f.seconds_per_frame_3d && `${f.seconds_per_frame_3d} s`], ['Peak memory', `${f.peak_memory_gb} GB`], ['Shots reused', `${f.shots_from_cache} of ${shots.size}`]])))),
      h('p.note.pencil', {}, h('b', {}, 'Not measured: '), 'acting, humour, beauty and story. Watch the film and judge those yourself.'));
  });
  setTimeout(() => show(renders[0].id));
  return h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Quality report'), select('', renders.map((r) => [r.id, `${r.kind === 'film' ? 'Film' : 'Preview'}, ${when(r.created_at)}`]), renders[0].id, show, { name: 'Which film' })), box);
}
