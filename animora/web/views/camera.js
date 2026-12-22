import { h, fill, words } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { ask, button, empty, load, oops, select, slider, toast } from '../lib/ui.js';
import { edit, flush, nameOf, newId, now } from '../lib/state.js';
import { frameUrl } from './board.js';

const TYPES = ['establishing', 'wide', 'medium', 'two_shot', 'close_up', 'extreme_close_up', 'over_shoulder'], MOVES = ['static', 'push_in', 'pull_out', 'pan', 'tilt', 'track', 'crane_up', 'orbit', 'rack_focus', 'shake'];
const opt = (l) => l.map((x) => [x, words(x)]);
const said = (b) => (b.kind === 'line' ? `${nameOf(b.character)}: ${b.text.slice(0, 40)}` : b.kind === 'action' ? `${nameOf(b.character)} ${words(b.verb).toLowerCase()}` : 'Pause');

export default async function camera(go) {
  const p = now.project, box = h('div');
  let id = new URLSearchParams(location.search).get('shot'), at = .5, timer = null, gone = false;
  if (!p.scenes.some((s) => s.beats.length)) return h('div.stack.big', {}, h('h1', {}, 'Camera'), empty('No shots yet', 'Build scenes from your story first.', h('a.btn.go', { href: `/film/${p.id}/story` }, 'Go to Story')));
  const caps = get('/capabilities');
  async function draw() {
    await flush();
    const d = await get(`/projects/${p.id}/storyboard`);
    const cur = d.shots.find((x) => x.shot.id === id && x.seconds) || d.shots.find((x) => x.seconds);
    id = cur.shot.id;
    const scene = p.scenes.find((x) => x.id === cur.scene), all = d.shots.filter((x) => x.scene === scene.id), own = () => { if (!scene.shots.length || !scene.shots.some((x) => x.id === id)) scene.shots = all.map((x) => structuredClone(x.shot)); return scene.shots.find((x) => x.id === id); };
    const x = cur.shot, again = () => load(box, 'Moving the camera', draw);
    const set = (k) => (v) => { edit(() => { own()[k] = v; }); clearTimeout(timer); timer = setTimeout(() => !gone && again(), 250); };
    const pic = h('img.big', { src: frameUrl(id, d.key, at, 960), alt: `${words(x.type)} of ${nameOf(x.subject)}` });
    const scrub = h('input', { type: 'range', min: 0, max: 1, step: .02, 'aria-label': 'Moment in the shot', oninput: () => { at = Number(scrub.value); clearTimeout(timer); timer = setTimeout(() => { pic.src = frameUrl(id, d.key, at, 960); }, 70); } });
    scrub.value = at;
    const still = h('div');
    if (cur.still) fill(still, h('figure', {}, h('img.big', { src: `/api/projects/${p.id}/stills/${cur.still}.png`, alt: 'Rendered frame' }), h('figcaption.faint', {}, 'Rendered frame, middle of the shot')));
    async function wait(job) {
      while (!gone) {
        const j = await get(`/jobs/${job.id}`);
        if (j.status === 'done') { if (j.kind === 'still') again(); else fill(still, h('video', { controls: true, src: `/api/projects/${p.id}/takes/${j.id}.mp4` }), h('p.faint', {}, 'Generated take. It is kept next to your film and is not cut into it.')); return; }
        if (['failed', 'cancelled'].includes(j.status)) { fill(still, h('p.note.bad', {}, j.error || 'Cancelled.')); return; }
        fill(still, h('p.soft', { role: 'status' }, h('span.spin'), ` ${j.status === 'queued' ? 'Waiting for the queue' : j.stage}`));
        await new Promise((r) => setTimeout(r, 1500));
      }
    }
    const gen = h('div');
    caps.then(({ capabilities: c }) => {
      const wan = c.find((k) => k.key === 'wan'), comfy = c.find((k) => k.key === 'comfyui');
      if (comfy?.status !== 'experimental') return;
      const prompt = h('input', { maxlength: 600, placeholder: 'The two friends laugh as wind moves the grass' });
      fill(gen, h('div.sheet.stack', {}, h('h3', {}, 'Generated take (experimental)'), h('p.faint', {}, `Uses your own ComfyUI with Wan 2.2. ${wan.detail}`), prompt, button('Generate take', async () => { const j = await post(`/projects/${p.id}/jobs`, { kind: 'take', shot: id, prompt: prompt.value }); wait(j).catch(oops); })));
    }).catch(() => {});
    return h('div.two.cam', {}, h('div.stack', {}, pic, scrub, h('div.reel', {}, all.map((s, i) => h('button.thumb', { 'aria-current': s.shot.id === id ? 'true' : null, disabled: !s.seconds, title: s.seconds ? s.shot.note : 'Too short to show, so the film stays on the shot before', onclick: () => { id = s.shot.id; at = .5; again(); } }, s.seconds ? h('img', { src: frameUrl(s.shot.id, d.key, .5, 240), alt: '' }) : null, h('span', {}, `${i + 1}. ${words(s.shot.type)}`)))), still),
      h('div.stack', {}, h('div.sheet.stack', {}, h('h2', {}, `Shot ${all.indexOf(cur) + 1}: ${words(x.type)}`), h('p.faint', {}, `${cur.seconds.toFixed(1)} seconds. ${x.note}`),
        select('Frame', opt(TYPES), x.type, set('type')), select('On', p.characters.map((c) => [c, nameOf(c)]), x.subject, set('subject')), select('Move', opt(MOVES), x.move, set('move')), select('Height', [['eye', 'Eye level'], ['low', 'Low'], ['high', 'High']], x.height, set('height')),
        slider('Angle', x.azimuth, [-75, 75, 1], set('azimuth'), { show: (v) => `${v}°` }), slider('Background blur', x.depth_of_field, [0, 1, .05], set('depth_of_field'), { show: (v) => `${Math.round(v * 100)}%` }), select('Comes in with a', [['cut', 'Cut'], ['dissolve', 'Dissolve'], ['fade', 'Fade through black']], x.transition, set('transition')), select('Starts at', scene.beats.map((b) => [b.id, said(b)]), x.start_beat, set('start_beat'))),
      h('div.row', {}, button('Render a finished frame', async () => { await flush(); wait(await post(`/projects/${p.id}/jobs`, { kind: 'still', shot: id })).catch(oops); }), button('Split shot', () => {
        const used = new Set(all.map((s) => s.shot.start_beat)), order = scene.beats.map((b) => b.id), next = order.slice(order.indexOf(x.start_beat) + 1).find((b) => !used.has(b));
        if (!next) { toast('There is no later line or action left to start a new shot on.', { bad: true }); return; }
        edit(() => { const mine = own(), n = { ...structuredClone(mine), id: newId('shot'), start_beat: next, transition: 'cut', note: 'Added by hand' }; scene.shots.splice(scene.shots.indexOf(mine) + 1, 0, n); id = n.id; }); again();
      }), all.length > 1 && button('Remove shot', () => { if (all[0].shot.id === id) { toast('The first shot opens the scene. Change it instead.', { bad: true }); return; } edit(() => { own(); scene.shots = scene.shots.filter((s) => s.id !== id); }); id = all[0].shot.id; again(); }, { cls: 'quiet' })),
      button('Let the director plan this scene again', async () => { if (await ask('Replace the shots in this scene?', 'Your changes to these shots are lost. Other scenes stay as they are.', 'Plan again')) { edit(() => { scene.shots = []; }); id = null; again(); } }), h('p.faint', {}, 'The camera always stays on one side of the action, so characters never swap sides between shots.'), gen));
  }
  setTimeout(() => load(box, 'Setting up the shots', draw));
  return { node: h('div.stack.big', {}, h('h1', {}, 'Camera'), box), leave: () => { gone = true; clearTimeout(timer); } };
}
