import { h, fill, words } from '../lib/dom.js';
import { del, get, post, upload } from '../lib/api.js';
import { ask, button, empty, oops, pick, play, select, toast } from '../lib/ui.js';
import { DELIVERY } from '../lib/options.js';
import { edit, flush, nameOf, now } from '../lib/state.js';

const FEEL = ['neutral', 'happy', 'sad', 'angry', 'afraid', 'surprised', 'sarcastic', 'confused', 'excited', 'laughing'];
const LANG = { en: 'English', hi: 'Hindi', kn: 'Kannada' };
const grow = (t) => { t.style.height = 'auto'; t.style.height = `${t.scrollHeight + 2}px`; };

export default async function dialogue(go) {
  const box = h('div.stack.big');
  const [caps, voices] = await Promise.all([get('/capabilities'), get('/voices')]);
  const writer = caps.writers.find((w) => ['ollama', 'local'].includes(w.id) && w.ready);
  let mic = null;
  async function send(b, file) {
    const ok = await ask('Whose voice is this?', 'Use only your own voice, or the voice of someone who agreed to be in this film. The app performs the recording as it is and never copies a voice.', 'I have permission');
    if (!ok) return;
    await flush();
    const d = await upload(`/projects/${now.id}/recordings/${b.id}?consent=true`, file);
    b.recording = d.recording; now.revision = d.revision; toast('Recording added to the line.'); draw();
  }
  async function record(b, btn) {
    if (mic) { mic.stop(); return; }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true }).catch(() => { throw new Error('The browser has no access to a microphone. Allow it, or upload a file.'); });
    const parts = [];
    mic = new MediaRecorder(stream);
    mic.ondataavailable = (e) => parts.push(e.data);
    mic.onstop = () => { stream.getTracks().forEach((t) => t.stop()); const f = new File(parts, 'recording.webm', { type: mic.mimeType }); mic = null; send(b, f).catch(oops).finally(draw); };
    mic.start();
    setTimeout(() => { fill(btn, 'Stop recording'); btn.disabled = false; btn.classList.add('go'); });
  }
  function row(b) {
    const p = now.project, lang = p.output.language, off = p.dialogue_locked;
    const t = h('textarea', { rows: 1, maxlength: 600, readOnly: off, 'aria-label': `${nameOf(b.character)}'s line`, title: off ? 'Dialogue is locked. Unlock it above to edit.' : null, oninput: () => grow(t), onchange: () => { if (t.value.trim()) edit(() => { b.text = t.value; }); else t.value = b.text; } });
    t.value = b.text;
    const tr = lang !== 'en' && h('textarea.trans', { rows: 1, maxlength: 600, placeholder: `${LANG[lang]} text`, 'aria-label': `${LANG[lang]} text`, oninput: () => grow(tr), onchange: () => edit(() => { if (tr.value.trim()) b.translations[lang] = tr.value.trim(); else delete b.translations[lang]; }) });
    if (tr) tr.value = b.translations[lang] || '';
    setTimeout(() => { grow(t); if (tr) grow(tr); });
    return h('div.line', {}, h('b', {}, nameOf(b.character)), h('div.stack.tight', {}, t, tr), select('', FEEL.map((x) => [x, words(x)]), b.emotion, (v) => edit(() => { b.emotion = v; }), { name: 'Feeling' }), !b.recording && select('', Object.entries(DELIVERY), b.delivery ?? '', (v) => edit(() => { b.delivery = v; }), { name: 'How it is said' }),
      h('div.row', {}, button('Play', async () => { await flush(); const r = await fetch(`/api/projects/${now.id}/lines/${b.id}.wav`); if (!r.ok) throw new Error((await r.json()).error); await play(await r.blob()); }, { cls: 'small' }),
        b.recording ? button('Remove recording', async () => { await flush(); const d = await del(`/projects/${now.id}/recordings/${b.id}`); now.revision = d.revision; b.recording = null; draw(); }, { cls: 'small' })
          : [button('Record', (btn) => record(b, btn), { cls: 'quiet small' }), button('Upload', () => pick('audio/*,.wav,.mp3,.m4a,.ogg,.flac', (f) => send(b, f)), { cls: 'quiet small' })]),
      h('span.tag', { class: b.recording ? 'ok' : voices.languages[lang].ready ? '' : 'warn' }, b.recording ? 'Recorded voice' : voices.languages[lang].ready ? 'Generated voice' : 'Needs a recording'));
  }
  function draw() {
    const p = now.project, lang = p.output.language, lines = p.scenes.flatMap((s) => s.beats.filter((b) => b.kind === 'line'));
    const missing = lang === 'en' ? [] : lines.filter((b) => !b.translations[lang] && !b.recording);
    fill(box, h('div.row.end', {}, h('h1', {}, 'Dialogue'), h('div.row', {}, select('Spoken language', Object.entries(LANG), lang, (v) => { edit(() => { p.output.language = v; }); draw(); }), button(p.dialogue_locked ? 'Unlock dialogue' : 'Lock dialogue', () => { edit(() => { p.dialogue_locked = !p.dialogue_locked; }); draw(); }))),
      !voices.languages[lang].ready && h('p.note.warn', {}, voices.languages[lang].note),
      missing.length > 0 && h('div.note.row.end', {}, h('span', {}, `${missing.length} ${missing.length === 1 ? 'line has' : 'lines have'} no ${LANG[lang]} text yet.`), writer ? button('Draft translations', async () => {
        const some = missing.slice(0, 40), d = await post(`/projects/${now.id}/story/translate`, { lines: some.map((b) => b.text), language: lang, engine: writer.id });
        edit(() => some.forEach((b, i) => { b.translations[lang] = d.lines[i]; })); draw(); toast('Drafts added. Ask a native speaker to check them.');
      }, { cls: 'small' }) : h('span.faint', {}, 'Type them below, or install the free local model to draft them.')),
      lines.length ? p.scenes.filter((s) => s.beats.some((b) => b.kind === 'line')).map((s) => h('section.stack.tight', {}, h('h2', {}, s.title), s.beats.filter((b) => b.kind === 'line').map(row))) : empty('Nobody speaks yet', 'Lines appear here once you build scenes from your story.', h('a.btn.go', { href: `/film/${now.id}/story` }, 'Go to Story')));
  }
  draw();
  return { node: box, leave: () => mic?.stop() };
}
