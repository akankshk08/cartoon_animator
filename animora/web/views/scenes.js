import { h, s as svg, fill, words } from '../lib/dom.js';
import { ask, button, check, empty, field, select, text } from '../lib/ui.js';
import { options } from '../lib/options.js';
import { edit, nameOf, newId, now, person } from '../lib/state.js';

const AIM = new Set(['walk', 'run', 'jump', 'fall', 'turn', 'climb', 'grab', 'throw', 'toss_up', 'push', 'pull', 'point', 'look', 'give', 'chase', 'sneak', 'eat', 'fly', 'punch', 'hug', 'high_five', 'sniff', 'roar']);
const TO = new Set(['push', 'pull', 'throw', 'give']);
const opt = (l) => l.map((x) => [x, words(x)]);
const isXY = (t) => /^-?[\d.]+,-?[\d.]+$/.test(t || '');

// The set from above. Drag people and props to where the scene starts.
function stage(sc, changed) {
  const X = 7, Y = 2.2, W = 700, H = 230, px = (x) => (x + X) / (2 * X) * W, py = (y) => H - 40 - (y + Y / 2) / Y * (H - 70);
  const el = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'stage', role: 'group', 'aria-label': 'Set seen from above' });
  el.append(svg('rect', { x: 0, y: 0, width: W, height: H - 26, class: 'floor' }), ...Array.from({ length: 13 }, (_, i) => svg('line', { x1: px(i - 6), x2: px(i - 6), y1: 0, y2: H - 26, class: 'tick' })), svg('text', { x: W / 2, y: H - 8, class: 'cap' }, 'Camera side'));
  const ids = [...new Set(sc.beats.map((b) => b.character).filter(Boolean))];
  const items = [...ids.map((id, i) => ({ name: nameOf(id), fill: person(id)?.appearance.palette.fur, r: 15, get: () => sc.marks[id] ?? [(i - (ids.length - 1) / 2) * 1.5, 0], set: (v) => { sc.marks[id] = v; } })),
    ...sc.props.filter((p) => !p.held_by).map((p) => ({ name: words(p.kind), fill: p.colour, r: 8, get: () => p.at ?? [0, -.2], set: (v) => { p.at = v; } }))];
  for (const it of items) {
    const g = svg('g', { class: 'who', tabindex: 0, role: 'button', 'aria-label': `${it.name}. Use the arrow keys to move.` }, svg('circle', { r: it.r, fill: it.fill || '#888' }), svg('text', { y: it.r + 15 }, it.name));
    const put = () => { const [x, y] = it.get(); g.setAttribute('transform', `translate(${px(x)},${py(y)})`); };
    const move = (x, y) => { it.set([Math.round(Math.max(-6.5, Math.min(6.5, x)) * 100) / 100, Math.round(Math.max(-1, Math.min(1, y)) * 100) / 100]); put(); };
    g.addEventListener('pointerdown', (e) => { g.setPointerCapture(e.pointerId); const m = (q) => { const r = el.getBoundingClientRect(); move((q.clientX - r.left) / r.width * 2 * X - X, ((H - 40 - (q.clientY - r.top) / r.height * H) / (H - 70)) * Y - Y / 2); }; const up = () => { g.removeEventListener('pointermove', m); g.removeEventListener('pointerup', up); changed(); }; g.addEventListener('pointermove', m); g.addEventListener('pointerup', up); });
    g.addEventListener('keydown', (e) => { const d = { ArrowLeft: [-.1, 0], ArrowRight: [.1, 0], ArrowUp: [0, .1], ArrowDown: [0, -.1] }[e.key]; if (d) { e.preventDefault(); const [x, y] = it.get(); move(x + d[0], y + d[1]); changed(); } });
    put(); el.append(g);
  }
  return el;
}

export default async function scenes() {
  const box = h('div.stack.big'), o = await options(), VERBS = o.verbs, FEEL = o.emotions;
  let id = new URLSearchParams(location.search).get('s');
  const touch = () => edit();
  function beat(sc, b, i) {
    const people = now.project.characters.map((c) => [c, nameOf(c)]);
    const aims = [['', 'Nothing'], ...people.filter(([c]) => c !== b.character), ...sc.props.map((p) => [p.id, words(p.kind)]), ['xy', 'A place on the set']];
    const swap = (d) => { const j = i + d; if (j < 0 || j >= sc.beats.length) return; [sc.beats[i], sc.beats[j]] = [sc.beats[j], sc.beats[i]]; touch(); draw(); };
    const place = isXY(b.target) && field('Metres right of centre', h('input', { type: 'number', step: .1, min: -7, max: 7, value: parseFloat(b.target), onchange: (e) => { b.target = `${Number(e.target.value) || 0},${b.target.split(',')[1]}`; touch(); } }));
    return h('li.beat', { class: b.kind }, h('span.num.faint', {}, i + 1), h('div.stack.tight', {}, h('div.beat-main', {},
      b.kind !== 'pause' && select('', people, b.character, (v) => { b.character = v; touch(); }, { name: 'Who' }),
      b.kind === 'line' ? h('p', {}, b.text) : b.kind === 'action' ? [select('', opt(VERBS), b.verb, (v) => { b.verb = v; if (!AIM.has(v)) b.target = null; if (!TO.has(v)) b.to = null; b.outcome = ['toss_up', 'throw'].includes(v) ? b.outcome || 'catch' : ''; touch(); draw(); }, { name: 'Action' }),
        AIM.has(b.verb) && select('', aims, isXY(b.target) ? 'xy' : b.target || '', (v) => { b.target = v === 'xy' ? '2,0' : v || null; touch(); draw(); }, { name: 'Toward' }), b.verb === 'toss_up' && select('', [['catch', 'Catches it'], ['bonk', 'It lands on the head'], ['slip', 'It slips away']], b.outcome || 'catch', (v) => { b.outcome = v; if (v !== 'catch' && !isXY(b.target)) b.target = '2.5,0'; touch(); draw(); }, { name: 'Outcome' }), TO.has(b.verb) && select('', [['', b.verb === 'give' || b.verb === 'throw' ? 'to nobody' : 'the usual distance'], ...people.filter(([c]) => c !== b.character).map(([c, n]) => [c, `to ${n}`]), ...(isXY(b.to) ? [[b.to, 'to a place']] : [])], b.to || '', (v) => { b.to = v || null; touch(); }, { name: 'Where to' })] : h('p.soft', {}, 'Pause')),
    h('details', {}, h('summary.faint', {}, `Timing${b.with_previous ? ': together with the one before' : b.duration ? `: ${b.duration} s` : ''}`), h('div.fields', {}, place,
      b.kind !== 'line' && field('Seconds (empty = automatic)', h('input', { type: 'number', step: .1, min: .1, max: 30, value: b.duration ?? '', onchange: (e) => { const v = Number(e.target.value); b.duration = v ? Math.max(.1, Math.min(30, v)) : null; touch(); } })),
      field('Start later by', h('input', { type: 'number', step: .1, min: -5, max: 10, value: b.offset, onchange: (e) => { b.offset = Math.max(-5, Math.min(10, Number(e.target.value) || 0)); touch(); } })), b.kind !== 'line' && select('Feeling', opt(FEEL), b.emotion, (v) => { b.emotion = v; touch(); }), i > 0 && check('Starts together with the one before', b.with_previous, (v) => { b.with_previous = v; touch(); draw(); })))),
    h('div.row.tools', {}, h('button.quiet.small', { 'aria-label': 'Move up', disabled: !i, onclick: () => swap(-1) }, 'Up'), h('button.quiet.small', { 'aria-label': 'Move down', disabled: i === sc.beats.length - 1, onclick: () => swap(1) }, 'Down'), button('Remove', async () => { if (b.kind === 'line' && !await ask('Remove this line?', `"${b.text}" leaves the film.`, 'Remove', true)) return; sc.beats.splice(i, 1); touch(); draw(); }, { cls: 'quiet small' })));
  }
  function draw() {
    const p = now.project, sc = p.scenes.find((x) => x.id === id) || p.scenes[0];
    const add = () => { const n = { id: newId('scene'), title: `Scene ${p.scenes.length + 1}`, location: 'meadow', time: 'day', weather: 'clear', marks: {}, props: [], beats: [], shots: [] }; p.scenes.push(n); id = n.id; touch(); draw(); };
    if (!sc) { fill(box, h('h1', {}, 'Scenes'), empty('No scenes yet', 'Build them from your story, or start with an empty one.', h('a.btn.go', { href: `/film/${now.id}/story` }, 'Go to Story'), button('Add an empty scene', add))); return; }
    id = sc.id;
    const set = (k) => (v) => { sc[k] = v; touch(); };
    const who = p.characters[0];
    const line = h('input', { maxlength: 600, placeholder: 'New line' });
    let speaker = who;
    const put = (b) => { sc.beats.push({ id: newId('b'), kind: 'action', character: null, text: '', translations: {}, emotion: 'neutral', delivery: '', recording: null, verb: null, target: null, to: null, outcome: '', reason: '', duration: null, with_previous: false, offset: 0, ...b }); touch(); draw(); };
    fill(box, h('div.row.end', {}, h('h1', {}, 'Scenes'), h('div.row', {}, p.scenes.length > 1 && select('', p.scenes.map((x, i) => [x.id, `${i + 1}. ${x.title}`]), sc.id, (v) => { id = v; draw(); }, { name: 'Scene' }), button('Add scene', add), p.scenes.length > 1 && button('Remove scene', async () => { if (await ask(`Remove ${sc.title}?`, 'Its lines, actions and shots leave the film.', 'Remove', true)) { p.scenes = p.scenes.filter((x) => x !== sc); touch(); draw(); } }, { cls: 'quiet' }))),
      h('div.fields.wide', {}, text('Title', sc.title, (v) => { sc.title = v || 'Scene'; touch(); }, { max: 120 }), select('Place', opt(o.locations), sc.location, set('location')), select('Time', opt(o.times), sc.time, set('time')), select('Weather', opt(o.weathers), sc.weather, set('weather'))),
      h('section.stack.tight', {}, h('h2', {}, 'Where everyone starts'), stage(sc, touch)),
      h('div.two', {}, h('section.stack', {}, h('h2', {}, 'What happens'), sc.beats.length ? h('ol.beats', {}, sc.beats.map((b, i) => beat(sc, b, i))) : h('p.soft', {}, 'Nothing yet. Add a line or an action below.'),
        who ? h('div.sheet.stack', {}, h('div.row', {}, select('', p.characters.map((c) => [c, nameOf(c)]), who, (v) => { speaker = v; }, { name: 'Who' }), h('div.grow', {}, line)), h('div.row', {}, button('Add line', () => { if (line.value.trim()) put({ kind: 'line', character: speaker, text: line.value.trim() }); else line.focus(); }), button('Add action', () => put({ character: speaker, verb: 'wave' })), button('Add pause', () => put({ kind: 'pause', duration: .8 })))) : h('p.note', {}, 'Add somebody to the cast first.')),
      h('section.sheet.stack', {}, h('h2', {}, 'Props'), sc.props.map((q) => h('div.stack.tight.prop', {}, h('div.fields', {}, select('Kind', opt(o.props), q.kind, (v) => { q.kind = v; touch(); draw(); }), select('Held by', [['', 'Nobody'], ...p.characters.map((c) => [c, nameOf(c)])], q.held_by || '', (v) => { q.held_by = v || null; if (!v && !q.at) q.at = [1.5, -.15]; touch(); draw(); }), field('Colour', h('input', { type: 'color', value: q.colour.toLowerCase(), onchange: (e) => { q.colour = e.target.value; touch(); draw(); } })), field('Size (cm)', h('input', { type: 'number', min: 8, max: 160, value: Math.round(q.size * 200), onchange: (e) => { q.size = Math.max(.04, Math.min(.8, Number(e.target.value) / 200)); touch(); } }))),
        button('Remove prop', () => { sc.props = sc.props.filter((x) => x !== q); sc.beats.forEach((b) => { if (b.target === q.id) b.target = null; }); touch(); draw(); }, { cls: 'quiet small' }))), button('Add prop', () => { sc.props.push({ id: newId('prop'), kind: 'ball', size: .16, colour: '#E8484F', at: [1.5, -.15], held_by: null }); touch(); draw(); }))));
  }
  draw();
  return box;
}
