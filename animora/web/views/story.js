import { h, fill, words } from '../lib/dom.js';
import { get, post, upload } from '../lib/api.js';
import { ask, button, check, field, pick, select, slider, toast } from '../lib/ui.js';
import { follow } from '../lib/draft.js';
import { adopt, edit, flush, nameOf, now } from '../lib/state.js';

const HELP = `Title: The Lost Kite

SCENE 1: A windy hill (meadow, morning)
[Asha runs to Bobo]
Asha (excited): It went over the trees!
Bobo (sarcastic): Trees are famous for that.
[Asha laughs]`;

export default async function story(go) {
  const p = now.project, base = `/projects/${p.id}`;
  const area = h('textarea.script', { rows: 20, maxlength: 200000, placeholder: HELP, 'aria-label': 'Screenplay', spellcheck: 'true' });
  area.value = p.story;
  const news = h('div.stack.tight'), tips = h('div.stack.tight');
  const report = (d) => fill(news, d.new_characters?.length ? h('p.note', {}, `New characters were designed: ${d.new_characters.join(', ')}. Change how they look on the Cast page.`) : null,
    (d.notes || []).map((x) => h('p.note.warn', {}, x)), d.skipped?.length ? h('div.note.warn.stack.tight', {}, h('b', {}, 'No built-in animation covers these directions, so they were left out:'), h('ul', {}, d.skipped.map((x) => h('li', {}, x)))) : null);
  async function build() {
    if (now.project.scenes.length && !await ask('Rebuild all scenes from this text?', 'Shots, timing and staging that you changed by hand are replaced. Your text is stored exactly as you wrote it.', 'Rebuild scenes')) return;
    await flush();
    const d = await post(`${base}/story/parse`, { revision: now.revision, text: area.value });
    adopt(d); report(d); offers();
    toast(`${d.project.scenes.length} ${d.project.scenes.length === 1 ? 'scene is' : 'scenes are'} ready.`, { action: 'See the storyboard', run: () => go(`/film/${p.id}/board`) });
  }
  async function offers(fresh) {
    if (now.project.story_mode === 'manual') return fill(tips, h('p.soft', {}, 'This film uses your words exactly, so the app makes no suggestions.'));
    const { suggestions } = fresh ? (await flush(), await post(`${base}/suggestions`)) : await get(`${base}/suggestions`);
    const answer = (s, accept) => async () => { await flush(); adopt(await post(`${base}/suggestions/${s.id}`, { accept, revision: now.revision })); offers(); };
    fill(tips, suggestions.map((s) => h('div.note.pencil.stack.tight', {}, h('p', {}, s.why), s.patch?.shows?.length > 0 && h('p.faint', {}, `Adds to the film: ${s.patch.shows.join('. ')}.`), h('div.row', {}, s.kind !== 'note' && button('Accept', answer(s, true), { cls: 'small' }), button(s.kind === 'note' ? 'Dismiss' : 'Reject', answer(s, false), { cls: 'quiet small' })))),
      !suggestions.length && h('p.soft', {}, fresh ? 'No suggestions. The script already covers the basics.' : 'Ask for ideas about reactions, pacing and emotion. Nothing changes until you accept.'));
  }
  const writers = h('div.stack.tight', {}, h('p.soft', {}, 'Checking which writers are available'));
  get('/capabilities').then(({ writers: w }) => {
    let engine = 'outline', minutes = 1;
    const idea = h('textarea', { rows: 3, maxlength: 4000, placeholder: 'A small bear finds a lantern that is afraid of the dark.' });
    const note = h('p.faint', {}, w[0].note), wait = h('div.stack.tight');
    fill(writers, field('Your idea', idea), select('Writer', w.map((x) => [x.id, x.ready ? x.name : `${x.name}, not ready`]), engine, (v) => { engine = v; fill(note, w.find((x) => x.id === v).note); }), note, slider('Length', minutes, [.5, 10, .5], (v) => { minutes = v; }, { show: (v) => `about ${v} min` }),
      button('Write a draft', async () => {
        if (idea.value.trim().length < 3) { toast('Describe the idea in a sentence first.', { bad: true }); idea.focus(); return; }
        if (area.value.trim() && !await ask('Replace the text in the editor?', 'The draft replaces what is in the editor now. Scenes change only when you press Build scenes.', 'Replace text')) return;
        await flush();
        const d = await follow(`${base}/story`, await post(`${base}/story/generate`, { idea: idea.value, engine, minutes }), wait);
        if (!d) return;
        area.value = d.text; toast('Draft written. Edit it, then build the scenes.');
      }, { cls: 'go' }), wait, h('p.faint', {}, 'Everybody in the cast gets a part, however many there are. An episode also continues what its series remembers.'), h('p.faint', {}, 'Drafts can contain mistakes. Read them before you build.'));
  }).catch((e) => fill(writers, h('p.soft', {}, e.message)));
  offers();
  const series = h('div.fields', { hidden: p.format !== 'episode' }, field('Series', h('input', { value: p.series, maxlength: 120, onchange: (e) => edit((q) => { q.series = e.target.value; }) })), field('Season', h('input', { type: 'number', min: 1, max: 99, value: p.season, onchange: (e) => edit((q) => { q.season = Number(e.target.value) || 1; }) })), field('Episode', h('input', { type: 'number', min: 1, max: 999, value: p.episode, onchange: (e) => edit((q) => { q.episode = Number(e.target.value) || 1; }) })), button('Remember this episode', async () => { await flush(); const m = await post(`${base}/remember`); toast(`Kept. Later episodes know: ${m.summary.slice(0, 90)}…`); }, { cls: 'small', title: 'Finished films of an episode are remembered by themselves' }), h('a.btn.quiet.small', { href: '/series' }, 'Series and season plan'));
  return h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Story'), h('div.row', {}, button('Open a file', () => pick('.txt,.md,.markdown,.fountain,.pdf,.docx,.json', async (f) => {
    await flush();
    const d = await upload(`${base}/story/import`, f);
    if (d.project) { adopt(d); toast('The structured project was loaded.'); dispatchEvent(new Event('animora:refresh')); } else { area.value = d.text; toast('Text loaded. Press Build scenes when it looks right.'); }
  }), { title: 'TXT, Markdown, PDF, DOCX or JSON' }), button('Build scenes', build, { cls: 'go' }))),
  h('div.two', {}, h('div.stack', {}, area, h('p.faint', {}, 'Write lines as "Name (feeling): words", also "(whispering)", "(shouting)" or "(crying)", and actions as "[Name runs to Name]". Standard screenplay layout works too.'), news, scenes(go)),
    h('div.stack', {}, h('section.sheet.stack', {}, h('h2', {}, 'Film'), field('Title', h('input', { value: p.title, maxlength: 120, onchange: (e) => { if (e.target.value.trim()) edit((q) => { q.title = e.target.value.trim(); }); else e.target.value = now.project.title; } })),
      select('Format', [['standalone', 'Single film'], ['short_film', 'Short film'], ['episode', 'Episode in a series']], p.format, (v) => { edit((q) => { q.format = v; }); series.hidden = v !== 'episode'; }), series,
      check('Lock dialogue: spoken words can never be changed by suggestions', p.dialogue_locked, (v) => edit((q) => { q.dialogue_locked = v; }))),
    h('section.sheet.stack', {}, h('div.row.end', {}, h('h2', {}, 'Suggestions'), p.story_mode !== 'manual' && button('Suggest', () => offers(true), { cls: 'small' })), tips),
    h('section.sheet.stack', {}, h('h2', {}, 'Draft from an idea'), writers))));
}
function scenes(go) {
  const list = now.project.scenes;
  if (!list.length) return null;
  return h('section.stack.tight', {}, h('h2', {}, 'Scenes in this film'), list.map((s, i) => h('button.scene-row', { onclick: () => go(`/film/${now.id}/scenes?s=${s.id}`) }, h('b.num', {}, i + 1), h('span', {}, s.title, h('span.faint', {}, ` ${words(s.location)}, ${s.time}`)), h('span.faint', {}, `${s.beats.filter((b) => b.kind === 'line').length} lines, ${[...new Set(s.beats.map((b) => b.character).filter(Boolean))].map(nameOf).join(', ')}`))));
}
