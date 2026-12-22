// The character designer, used by the library and by each film's cast.
import { h, fill, words } from '../lib/dom.js';
import { del, post, put, upload } from '../lib/api.js';
import { ask, button, check, field, oops, pick, play, select, slider, text, toast } from '../lib/ui.js';

const FEEL = ['neutral', 'happy', 'sad', 'angry', 'afraid', 'surprised', 'sarcastic', 'confused', 'excited', 'laughing'];
const ACCENT = { a: 'American', b: 'British', h: 'Indian' };
export const voiceName = (v) => v.startsWith('kn_') ? words(v.slice(3)) : `${words(v.slice(3))}, ${ACCENT[v[0]] || ''} ${v[1] === 'f' ? 'female' : 'male'}`.replace('  ', ' ');

export function saver(c, changed) {
  let t = null, last = JSON.stringify(c), chain = Promise.resolve();
  return () => {
    changed?.();
    clearTimeout(t);
    t = setTimeout(() => { chain = chain.then(async () => { const body = JSON.stringify(c); if (body !== last) { await put(`/characters/${c.id}`, c); last = body; } }).catch(oops); }, 500);
  };
}
export function portrait(c, size = 'three', mood = 'happy') {
  const img = h('img.portrait', { alt: `${c.name}, drawn by the app` });
  let n = 0;
  img.redraw = async (view = size, expression = mood) => {
    size = view; mood = expression;
    const mine = ++n;
    try { const b = await post('/characters/draw', { character: c, view, expression }, 'blob'); if (mine !== n) return; const u = URL.createObjectURL(b); img.onload = () => URL.revokeObjectURL(u); img.src = u; } catch (e) { oops(e); }
  };
  img.redraw();
  return img;
}
const LANGS = { en: 'English', hi: 'Hindi', kn: 'Kannada' };
const TEST = { en: 'Hello! What a lovely day to drop a mango.', hi: 'नमस्ते! आज का दिन बहुत अच्छा है।', kn: 'ನಮಸ್ಕಾರ! ಇಂದು ತುಂಬಾ ಒಳ್ಳೆಯ ದಿನ.' };
export function voicePanel(c, voices, save, language = 'en') {
  const v = c.voice, off = c.locked;
  let lang = voices.languages[language]?.ready ? language : 'en', mood = 'neutral';
  const line = h('input', { value: TEST[lang], maxlength: 300 });
  const pickers = Object.keys(TEST).map((k) => select(`${LANGS[k]} voice`, voices.voices[k].map((x) => [x, voiceName(x)]), v.voices[k] ?? (v.voices.en?.[1] === 'm' ? 'kn_male' : 'kn_female'), (x) => { v.voices[k] = x; save(); }, { disabled: off }));
  const s = (name, key, range, show) => slider(name, v[key], range, (x) => { v[key] = x; save(); }, { show, disabled: off });
  const pct = (x) => `${Math.round(x * 100)}%`;
  return h('div.stack', {}, h('div.fields', {}, pickers), h('div.fields', {}, s('Pitch', 'pitch', [-8, 8, .1], (x) => `${x > 0 ? '+' : ''}${x}`), s('Speed', 'speed', [.6, 1.6, .02], pct), s('Energy', 'energy', [.4, 1.6, .05], pct), s('Expressiveness', 'expressiveness', [0, 2, .1], pct), s('Pause after a line', 'pause', [0, 1.5, .05], (x) => `${x} s`)),
    h('div.row', {}, h('div.grow', {}, field('Test line', line)), select('Feeling', FEEL.map((x) => [x, words(x)]), mood, (x) => { mood = x; }), select('Language', Object.keys(TEST).filter((k) => voices.languages[k].ready).map((k) => [k, LANGS[k]]), lang, (x) => { lang = x; line.value = TEST[x]; })),
    h('div.row', {}, button('Play test line', async () => play(await post('/voice/preview', { character: c, text: line.value, emotion: mood, language: lang }, 'blob')), { cls: 'go' })),
    h('p.faint', {}, 'Feelings change pace, pitch and loudness. The voice model has no direct control for acting, laughter or whispering. For those, upload a recorded performance on the Dialogue page.'));
}

export function designer(c, all, voices, { reload, gone }) {
  const off = c.locked, a = c.appearance, pic = portrait(c);
  const save = saver(c, () => pic.redraw());
  const s = (name, key, range, show) => slider(name, a[key], range, (v) => { a[key] = v; save(); }, { show, disabled: off });
  const pct = (v) => `${Math.round(v * 100)}%`;
  const opt = (name, key, list) => select(name, list.map((x) => [x, words(x)]), a[key], (v) => { a[key] = v; save(); }, { disabled: off });
  const colour = (name, key) => field(name, h('input', { type: 'color', value: a.palette[key].toLowerCase(), disabled: off, onchange: (e) => { a.palette[key] = e.target.value.toUpperCase(); save(); } }));
  const t = (name, key, opts) => text(name, c[key], (v) => { c[key] = v; save(); }, { disabled: off, area: true, rows: 2, ...opts });
  let view = 'three', mood = 'happy';
  const refs = h('div.refs', {}, ['front', 'side', 'back'].map((slot) => {
    const has = c.references.includes(`${slot}.png`);
    return h('div.stack.tight', {}, h('div.ref', {}, has ? h('img', { src: `/api/characters/${c.id}/references/${slot}.png?${Date.now()}`, alt: `${slot} reference` }) : h('span.faint', {}, words(slot))),
      !off && h('div.row', {}, button(has ? 'Replace' : 'Upload', () => pick('image/png,image/jpeg,image/webp', async (f) => {
        const rights = await ask('Do you own this picture?', 'Confirm only if you made this design or may use it commercially. If you do not confirm, commercial export stays blocked for films with this character.', 'I have the rights');
        const d = await upload(`/characters/${c.id}/references/${slot}?rights=${rights}`, f);
        if (await ask('Use the colours from this picture?', `Body ${d.palette.fur}, light area ${d.palette.belly}, accent ${d.palette.accent}. The pictures guide you and set colours; the app does not turn a picture into a 3D model.`, 'Use these colours')) { Object.assign(d.character.appearance.palette, d.palette); await put(`/characters/${c.id}`, d.character); }
        reload();
      }), { cls: 'small' }), has && button('Remove', async () => { await del(`/characters/${c.id}/references/${slot}`); reload(); }, { cls: 'quiet small' })));
  }));
  return h('div.two.person', {}, h('div.stack.big', {},
    h('section.stack', {}, h('h2', {}, 'Shape'), h('div.fields', {}, s('Height', 'height', [.5, 2.4, .02], (v) => `${v.toFixed(2)} m`), s('Head', 'head', [.14, .32, .005], pct), s('Body width', 'girth', [.09, .3, .005], pct), s('Legs', 'legs', [.14, .42, .01], pct), s('Limb thickness', 'limb', [.02, .09, .002], pct), s('Eyebrows', 'brow', [.4, 2.2, .1], pct)),
      h('div.fields', {}, opt('Ears', 'ears', ['long', 'round', 'pointed', 'horns', 'none']), opt('On the head', 'topper', ['sprout', 'tuft', 'cap', 'none']), opt('Clothing', 'clothing', ['scarf', 'vest', 'none']), opt('Tail', 'tail', ['puff', 'long', 'none'])), check('Glasses', a.glasses, (v) => { a.glasses = v; save(); }, { disabled: off })),
    h('section.stack', {}, h('h2', {}, 'Colour'), h('div.fields', {}, colour('Body', 'fur'), colour('Belly', 'belly'), colour('Clothing', 'accent'), colour('Nose', 'nose'), colour('Eyes', 'iris'))),
    h('section.stack', {}, h('h2', {}, 'Movement'), h('div.fields', {}, ...[['Bounce', 'bounce', [0, 2, .05]], ['Weight', 'weight', [.4, 2, .05]], ['Exaggeration', 'exaggeration', [.3, 2, .05]]].map(([n, k, r]) => slider(n, c.motion[k], r, (v) => { c.motion[k] = v; save(); }, { show: pct, disabled: off })))),
    h('section.stack', {}, h('h2', {}, 'Voice'), voicePanel(c, voices, save)),
    h('section.stack', {}, h('h2', {}, 'Who they are'), t('Description', 'description', { max: 2000 }), t('Personality', 'personality', { max: 1000 }), t('What they want', 'motivation', { max: 1000 }),
      all.filter((o) => o.id !== c.id).slice(0, 12).map((o) => text(`To ${o.name}`, c.relationships[o.id] || '', (v) => { if (v) c.relationships[o.id] = v; else delete c.relationships[o.id]; save(); }, { disabled: off })))),
  h('aside.stack.stick', {}, h('div.sheet.stack', {}, pic, h('div.row', {}, select('', ['three', 'front', 'side', 'back'].map((x) => [x, x === 'three' ? 'Three-quarter' : words(x)]), view, (v) => { view = v; pic.redraw(view, mood); }, { name: 'View' }), select('', FEEL.map((x) => [x, words(x)]), mood, (v) => { mood = v; pic.redraw(view, mood); }, { name: 'Expression' }))),
    h('div.sheet.stack', {}, h('span.tag', { class: off ? 'ok' : 'warn' }, off ? 'Approved and locked' : 'Not approved yet'), h('p.soft', {}, off ? 'Every film uses exactly this design. Unlock it to make changes.' : 'Approve the design to keep it identical in every film and episode.'),
      button(off ? 'Unlock' : 'Approve and lock', async () => { if (off && !await ask(`Unlock ${c.name}?`, 'Films you render after a change will not match the earlier ones.', 'Unlock')) return; if (!off) await put(`/characters/${c.id}`, c); await post(`/characters/${c.id}/lock`, { locked: !off }); reload(); }, { cls: off ? '' : 'go' })),
    h('div.sheet.stack', {}, h('h3', {}, 'Reference pictures'), refs),
    h('div.sheet.stack', {}, h('h3', {}, 'Rights'), text('Who made this design', c.source, (v) => { c.source = v; save(); }, { disabled: off }), check('I own this design or may use it commercially', c.rights_confirmed, (v) => { c.rights_confirmed = v; save(); }, { disabled: off })),
    !off && button('Delete character', async () => { if (await ask(`Delete ${c.name}?`, 'The character leaves the library.', 'Delete', true)) { await del(`/characters/${c.id}`); toast('Deleted.'); gone(); } }, { cls: 'quiet danger' })));
}
