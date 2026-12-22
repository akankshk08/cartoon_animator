import { h, fill, when, words } from '../lib/dom.js';
import { get, post, del } from '../lib/api.js';
import { ask, button, empty, field, select, toast } from '../lib/ui.js';

const MODES = [['2d', '2D Cartoon and Anime', 'Drawn characters with ink lines and cel shading. Choose a cartoon or an anime look. The fastest to render.'], ['3d', '3D Cartoon', 'Sculpted characters and sets with real light, rendered in Blender.'], ['cinematic', 'Cinematic', 'Directed like a film: sunbeams through air, shallow focus, motion blur and colour that follows the mood. The slowest.']];
const label = Object.fromEntries(MODES.map((m) => [m[0], m[1]]));

function card(p, again) {
  const pic = p.latest ? `/api/renders/${p.latest}/files/thumbnail.jpg` : p.scenes ? null : null;
  return h('article.film', {},
    h('a.film-pic', { href: `/film/${p.id}/${p.latest ? 'render' : 'story'}` }, pic ? h('img', { src: pic, alt: `Frame from ${p.title}`, loading: 'lazy' }) : h('span.faint', {}, p.scenes ? 'Not rendered yet' : 'No story yet')),
    h('div.row.end', {}, h('h3', {}, h('a', { href: `/film/${p.id}/story` }, p.title)), p.job === 'running' || p.job === 'queued' ? h('span.tag.run', {}, 'Rendering') : p.film ? h('span.tag.ok', {}, 'Film ready') : null),
    h('div.row.end', {}, h('span.faint', {}, `${label[p.mode]}, ${p.scenes} ${p.scenes === 1 ? 'scene' : 'scenes'}, ${when(p.updated_at)}`),
      h('span.row', {}, button('Copy', async () => { await post(`/projects/${p.id}/duplicate`); toast('Copied.'); again(); }, { cls: 'quiet small' }),
        button('Delete', async () => { if (await ask(`Delete ${p.title}?`, 'It disappears from this list. Rendered films stay in the data folder on your computer.', 'Delete', true)) { await del(`/projects/${p.id}`); again(); } }, { cls: 'quiet small' }))));
}

export default async function home(go) {
  const box = h('div.stack.big');
  let shown = [];
  async function draw(more) {
    const d = await get('/projects' + (more ? `?before=${more}` : ''));
    shown = more ? [...shown, ...d.projects] : d.projects;
    const first = !shown.some((p) => !p.id.startsWith('demo_')) && !localStorage.getItem('animora.welcome');
    fill(box, h('div.row.end', {}, h('h1', {}, 'Your films'), h('a.btn.go', { href: '/new' }, 'New film')),
      first && h('div.note.row.end', {}, h('div.stack.tight', {}, h('b', {}, 'Welcome. Three steps make a film.'), h('p.soft', {}, 'Write or paste a story, press Preview to watch a rough version, then render the finished film. The Last Mango below is a complete example you can open, change and render.')), button('Got it', () => { localStorage.setItem('animora.welcome', '1'); draw(); }, { cls: 'small' })),
      shown.length ? h('div.grid.films', {}, shown.map((p) => card(p, () => draw()))) : empty('No films yet', 'Start with one sentence, or open the example film.', h('a.btn.go', { href: '/new' }, 'New film'), button('Open the example', async () => { const x = await post('/projects/demo?mode=2d'); go(`/film/${x.project.id}/story`); })),
      d.next && button('Show older films', () => draw(d.next)));
  }
  await draw();
  return box;
}

export async function create(go) {
  const n = { title: '', mode: '2d', format: 'standalone', audience: 'family', story_mode: 'assisted', language: 'en' };
  const title = h('input', { maxlength: 120, placeholder: 'The Last Mango', required: true, oninput: () => { n.title = title.value; } });
  const how = [['generated', 'Write it for me', 'Give one idea. The app drafts the screenplay and you change what you like.'], ['assisted', 'Write it with me', 'You write. The app offers suggestions, and nothing changes until you accept one.'], ['manual', 'Use my words exactly', 'Your dialogue is locked. The app only stages and performs it.']];
  const set = (name, list) => h('fieldset.choices', {}, h('legend', {}, name === 'mode' ? 'Style' : 'Story'), list.map(([v, t, d]) => h('label.choice', {}, h('input', { type: 'radio', name, value: v, checked: n[name] === v, onchange: () => { n[name] = v; } }), h('span', {}, h('b', {}, t), h('span.soft', {}, d)))));
  const err = h('p.err', { role: 'alert' });
  return h('form.stack.big.narrow', { onsubmit: (e) => e.preventDefault() }, h('h1', {}, 'New film'), field('Title', title), err, set('mode', MODES), set('story_mode', how),
    h('div.fields', {}, select('Language', [['en', 'English'], ['hi', 'Hindi'], ['kn', 'Kannada']], n.language, (v) => { n.language = v; }), select('Format', [['standalone', 'Single film'], ['short_film', 'Short film'], ['episode', 'Episode in a series']], n.format, (v) => { n.format = v; }), select('Audience', ['preschool', 'kids', 'family', 'teen'].map((x) => [x, words(x)]), n.audience, (v) => { n.audience = v; })),
    h('div.row', {}, button('Create film', async () => {
      if (!title.value.trim()) { fill(err, 'Give the film a title. You can change it later.'); title.focus(); return; }
      n.title = title.value; const d = await post('/projects', n); go(`/film/${d.project.id}/story`);
    }, { cls: 'go' }), h('a.btn.quiet', { href: '/' }, 'Cancel')));
}
