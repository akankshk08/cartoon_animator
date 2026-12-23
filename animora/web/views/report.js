import { h, fill, clock, span, when, words } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, empty, load, select } from '../lib/ui.js';
import { flush, nameOf, now } from '../lib/state.js';

const facts = (rows) => h('dl.facts', {}, rows.filter((r) => r && r[1] !== null && r[1] !== undefined).map(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));

const PARTS = { technical: 'Technical checks', actions: 'Every action can be seen', rights: 'Rights', delivery: 'Picture size', person: 'Watched by a person' };
const GOOD = { passed: ['ok', 'Passed'], failed: ['bad', 'Not solved'], 'preview only': ['warn', 'Preview only'], open: ['warn', 'Still to do'] };

/** One answer for the whole film, then the separate questions behind it. Every fault leads to its shot and its second. */
function verdict(r, id, p, shots) {
  const v = r.readiness?.verdict;
  if (!v) return h('p.verdict', {}, h('span.tag', { class: r.status === 'passed' ? 'ok' : 'bad' }, r.status === 'passed' ? 'Technical checks passed' : 'Technical problems remain'));
  const ready = v.state !== 'not ready', film = `/api/renders/${id}/files/film.mp4`;
  const row = (x) => h('li', {}, x.still && h('img.proof', { src: `/api/renders/${id}/files/${x.still}`, alt: `The film at ${clock(x.t)}`, loading: 'lazy', width: 160 }), h('span', {}, x.text),
    typeof x.t === 'number' && h('a', { href: `${film}#t=${Math.max(0, x.t - .5).toFixed(2)}`, target: '_blank', rel: 'noopener' }, `Watch at ${clock(x.t)}`),
    shots.has(x.shot) && h('a', { href: `/film/${p.id}/camera?shot=${x.shot.replace(/_[de]$/, '')}` }, 'Open the shot'));
  return h('section.stack', {}, h('p.verdict', {}, h('span.tag', { class: ready ? 'warn' : 'bad' }, ready ? 'Ready for a person to watch and approve' : 'Not ready to publish')),
    h('div.stack.tight', {}, Object.entries(v.parts).map(([k, q]) => h('div', {}, h('p', {}, h('span.tag', { class: GOOD[q.state]?.[0] ?? 'warn' }, GOOD[q.state]?.[1] ?? words(q.state)), ` ${PARTS[k] ?? words(k)}`), q.items.length > 0 && h('ul.plain.faults', {}, q.items.map(row))))),
    r.readiness.not_measured?.length > 0 && h('p.faint', {}, `Actions nobody measured, so watch them yourself: ${r.readiness.not_measured.map(words).join(', ')}.`));
}

/** Each part of each action: when it happens and what the finished cut shows of it. */
function acting(r) {
  const all = r.actions?.all ?? [];
  if (!all.length) return null;
  const much = (n) => (typeof n === 'number' ? `${Math.round(n * 100)}%` : '');
  return h('details', {}, h('summary', {}, `Every action, phase by phase (${all.filter((x) => x.shown).length} of ${all.length} fully seen)`), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Action', 'Phase', 'At', 'Seen', 'Body', 'Object', 'Touch', 'Face'].map((x) => h('th', {}, x)))),
    h('tbody', {}, all.flatMap((x) => (x.phases ?? []).map((q) => { const s = q.worst ?? q.middle ?? {}; return h('tr', {}, h('td', {}, `${x.name ?? nameOf(x.who)}: ${words(x.action)}`), h('td', {}, q.phase), h('td.num', {}, clock(q.seconds ?? q.from)), h('td', {}, h('span.tag', { class: q.shown ? 'ok' : q.must ? 'bad' : 'warn' }, q.shown ? 'Yes' : q.must ? 'No' : 'No, optional')), h('td.num', {}, much(s.actor)), h('td.num', {}, much(s.prop)), h('td.num', {}, much(s.contact)), h('td.num', {}, much(s.face))); }))))));
}

export default async function report(go) {
  const p = now.project, box = h('div'), { renders } = await get(`/projects/${p.id}/renders`);
  if (!renders.length) return h('div.stack.big', {}, h('h1', {}, 'Quality report'), empty('Nothing to inspect yet', 'Every film and preview is checked frame by frame. The results appear here.', h('a.btn.go', { href: `/film/${p.id}/render` }, 'Go to Render')));
  const show = (id) => load(box, 'Opening the report', async () => {
    const r = await get(`/renders/${id}/files/report.json`), t = r.technical, f = r.performance, bad = [...t.errors, ...t.warnings];
    const shots = new Map(r.timeline.flatMap((s) => s.shots.map((x) => [x.id, x])));
    const redo = [...new Set(bad.map((x) => x.where).filter((x) => shots.has(x)))];
    return h('div.stack.big', {}, verdict(r, id, p, shots), acting(r),
      h('section.stack', {}, h('h2', {}, 'Found by the inspector'), bad.length ? h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Where', 'What', 'Weight'].map((x) => h('th', {}, x)))), h('tbody', {}, bad.map((x) => h('tr', {}, h('td', {}, shots.has(x.where) ? h('a', { href: `/film/${p.id}/camera?shot=${x.where}` }, `Shot at ${clock(shots.get(x.where).start)}`) : words(x.where)), h('td', {}, x.detail), h('td', {}, h('span.tag', { class: x.level === 'error' ? 'bad' : 'warn' }, x.level === 'error' ? 'Must fix' : 'Look at it'))))))) : h('p.soft', {}, 'Nothing. No blank, frozen or damaged frames, no missing lines, and nobody out of frame.'),
        redo.length > 0 && button(`Render ${redo.length === 1 ? 'this shot' : `these ${redo.length} shots`} again`, async () => { await flush(); await post(`/projects/${p.id}/jobs`, { kind: renders.find((x) => x.id === id).kind, force: redo }); go(`/film/${p.id}/render`); })),
      h('section.stack', {}, h('h2', {}, `Automatic corrections: ${r.correction_count}`), r.corrections.length ? h('ul.plain', {}, r.corrections.map((c) => h('li', {}, h('span.tag', { class: c.solved === false ? 'warn' : 'ok' }, c.solved === false ? 'Not solved' : 'Solved'), ` ${c.problem} `, h('span.faint', {}, `${c.action}, try ${c.attempt}`)))) : h('p.soft', {}, 'None were needed.')),
      r.craft && h('section.stack', {}, h('h2', {}, 'Craft indicators'), h('p.soft', {}, 'These numbers point at likely weak spots. They cannot tell whether the film is funny or moving.'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Indicator', 'Score', 'Measured', 'Idea'].map((x) => h('th', {}, x)))), h('tbody', {}, Object.entries(r.craft).map(([k, v]) => h('tr', {}, h('td', {}, words(k)), h('td.num', {}, h('span.tag', { class: v.score >= 60 ? 'ok' : 'warn' }, v.score)), h('td', {}, v.value), h('td', {}, v.advice || ''))))))),
      r.plans && h('details', {}, h('summary', {}, 'The director\'s plan for each scene'), r.timeline.map((s) => { const q = r.plans[s.scene]; return q && h('div.stack.tight', {}, h('h3', {}, s.title), facts([['Purpose', q.purpose], ['Mood', words(q.emotion)], ['Light', q.lighting], ['Music', words(q.music)], ['Leaves with', q.transition], ...Object.entries(q.objectives).map(([c, w]) => [nameOf(c), w])])); })),
      h('div.two', {}, h('section.stack', {}, h('h2', {}, 'Lip sync by line'), h('div.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Line', 'Method', 'How sure', 'Follows loudness', 'Closed mouths'].map((x) => h('th', {}, x)))), h('tbody', {}, Object.entries(t.speech).map(([k, v]) => h('tr', {}, h('td', {}, p.scenes.flatMap((s) => s.beats).find((b) => b.id === k)?.text ?? k), h('td', {}, { 'phoneme-timings': 'Speech sounds from the voice model', rhubarb: 'Rhubarb with the text', 'rhubarb-phonetic': 'Rhubarb, sound only', 'audio-analysis': 'Loudness only' }[v.engine] ?? v.engine), h('td', {}, v.confidence == null ? 'not recorded' : v.confidence >= .9 ? 'high' : v.confidence >= .6 ? 'medium' : 'low'), h('td.num', {}, v.energy_match.toFixed(2)), h('td.num', {}, v.mouth_closures)))))), h('p.faint', {}, '"Follows loudness" is a rough guide only, because loud sounds such as "ee" have a small mouth. Lines timed from speech sounds are accurate even when this number is low.')),
        h('div.stack.big', {}, h('section.stack', {}, h('h2', {}, 'Sound'), facts([['Loudness', `${t.audio.loudness_lufs} LUFS`], ['Highest peak', `${t.audio.peak_dbfs} dB`], ['Dialogue above the rest', t.audio.voice_over_bed_db === null ? null : `${t.audio.voice_over_bed_db} dB`]])),
          h('section.stack', {}, h('h2', {}, 'Movement'), Object.entries(t.motion).flatMap(([, m]) => Object.entries(m)).filter(([, v]) => v.max_speed_m_s !== undefined).map(([n, v]) => facts([[n, `foot slide ${v.max_foot_slide_mm} mm, top speed ${v.max_speed_m_s} m/s`]]))),
          h('section.stack', {}, h('h2', {}, 'Performance'), facts([['Length', clock(r.duration_s)], ['Picture', `${r.native_resolution.join(' x ')} at ${r.fps} fps, not enlarged`], ['Rendered on', f.device], ['Total time', span(f.total_s)], ['Per 3D frame', f.seconds_per_frame_3d && `${f.seconds_per_frame_3d} s`], ['Peak memory', `${f.peak_memory_gb} GB`], ['Shots reused', `${f.shots_from_cache} of ${shots.size}`]])))),
      h('p.note.pencil', {}, h('b', {}, 'Not measured: '), 'acting, humour, beauty and story. Watch the film and judge those yourself.'));
  });
  setTimeout(() => show(renders[0].id));
  return h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Quality report'), select('', renders.map((r) => [r.id, `${r.kind === 'film' ? 'Film' : 'Preview'}, ${when(r.created_at)}`]), renders[0].id, show, { name: 'Which film' })), box);
}
