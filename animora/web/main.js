import { h, fill } from './lib/dom.js';
import { get } from './lib/api.js';
import { failed, loading, toast } from './lib/ui.js';
import { now, open, onSave } from './lib/state.js';

const view = (f, name = 'default') => async (...a) => (await import(`./views/${f}.js`))[name](...a);
const STEPS = [['story', 'Story'], ['cast', 'Cast'], ['dialogue', 'Dialogue'], ['scenes', 'Scenes'], ['board', 'Storyboard'], ['camera', 'Camera'], ['sound', 'Sound'], ['render', 'Render'], ['report', 'Quality report'], ['export', 'Export']];
const PAGES = { story: view('story'), cast: view('cast'), dialogue: view('dialogue'), scenes: view('scenes'), board: view('board'), camera: view('camera'), sound: view('sound'), render: view('render'), report: view('report'), export: view('export') };
const TOP = [['/', 'Films'], ['/characters', 'Characters'], ['/series', 'Series'], ['/queue', 'Queue'], ['/system', 'This computer'], ['/about', 'Licences and privacy']];
const main = document.getElementById('main'), rail = document.getElementById('rail'), top = document.getElementById('top');
let leave = null, turn = 0;

export function go(path) { history.pushState(null, '', path); show(); }

function link(href, label, active, extra) { return h('a', { href, 'aria-current': active ? 'page' : null }, label, extra); }
const busy = h('span.busy', { hidden: true });
function header(path) {
  fill(top, h('a.brand', { href: '/', 'aria-label': 'Animora Studio, all films' }, h('img', { src: '/static/icon.svg', alt: '' }), h('span', {}, 'Animora Studio')),
    h('nav.topnav', { 'aria-label': 'Studio' }, TOP.map(([p, t]) => link(p, t, p === '/' ? path === '/' || path.startsWith('/film') : path.startsWith(p), p === '/queue' ? busy : null))));
}
const MODE = { '2d': '2D Cartoon and Anime', '3d': '3D Cartoon', cinematic: 'Cinematic' };
const saved = h('div.foot', { role: 'status' }, 'Saved');
onSave((x) => fill(saved, x));
function side(id, page) {
  const p = now.project;
  fill(rail, h('div.title', {}, p.title), h('div.meta', {}, MODE[p.mode]), STEPS.map(([k, t]) => link(`/film/${id}/${k}`, t, k === page)), saved);
}

async function show() {
  const mine = ++turn, path = location.pathname;
  leave?.(); leave = null;
  header(path);
  const film = path.match(/^\/film\/([a-z0-9_-]{1,48})(?:\/([a-z]+))?$/);
  if (!film) rail.replaceChildren();
  fill(main, loading('Opening'));
  scrollTo(0, 0);
  try {
    let el;
    if (path === '/') el = await view('home')(go);
    else if (path === '/new') el = await view('home', 'create')(go);
    else if (film && (!film[2] || PAGES[film[2]])) {
      const page = film[2] || 'story';
      await open(film[1]);
      if (mine !== turn) return;
      side(film[1], page);
      el = await PAGES[page](go);
    } else if (path === '/characters') el = await view('characters')(go);
    else if (/^\/characters\/[a-z0-9_-]{1,48}$/.test(path)) el = await view('characters', 'one')(path.split('/')[2], go);
    else if (path === '/series') el = await view('series')(go);
    else if (/^\/series\/[a-z0-9_-]{1,48}$/.test(path)) el = await view('series', 'one')(path.split('/')[2]);
    else if (path === '/queue') el = await view('queue')(go);
    else if (path === '/system') el = await view('system')(go);
    else if (path === '/about') el = await view('about')(go);
    else el = h('div.empty', {}, h('h1', {}, 'This page is not in the script'), h('p.soft', {}, 'The address does not lead anywhere. Your films are all on the first page.'), h('a.btn.go', { href: '/' }, 'Go to your films'));
    if (mine !== turn) return;
    const node = el.node || el;
    leave = el.leave || null;
    fill(main, node);
    const t = main.querySelector('h1');
    document.title = `${t ? t.textContent + ' | ' : ''}Animora Studio`;
  } catch (e) {
    if (mine !== turn) return;
    if (!e.status) console.error(e);
    fill(main, e.status === 404 ? h('div.empty', {}, h('h1', {}, 'Not found'), h('p.soft', {}, e.message), h('a.btn', { href: '/' }, 'Go to your films')) : failed(e, show));
  }
}
document.addEventListener('click', (e) => {
  const a = e.target.closest?.('a[href^="/"]');
  if (!a || a.target || a.hasAttribute('download') || e.metaKey || e.ctrlKey || e.shiftKey || a.getAttribute('href').startsWith('/api') || a.getAttribute('href').startsWith('/static')) return;
  e.preventDefault();
  go(a.getAttribute('href'));
});
addEventListener('popstate', show);
addEventListener('animora:refresh', show);

const seen = new Map();
let first = true;
async function pulse() {
  try {
    const { jobs } = await get('/jobs?limit=12');
    const n = jobs.filter((j) => ['queued', 'running'].includes(j.status)).length;
    busy.hidden = !n; busy.textContent = n;
    for (const j of jobs) {
      const old = seen.get(j.id);
      if (!first && old !== j.status && ['done', 'failed'].includes(j.status) && ['film', 'preview'].includes(j.kind))
        toast(j.status === 'done' ? `${j.title}: ${j.kind === 'film' ? 'the film' : 'the preview'} is ready.` : `${j.title}: ${j.error}`, { bad: j.status === 'failed', action: 'Open', run: () => go(`/film/${j.project_id}/render`) });
      seen.set(j.id, j.status);
    }
    first = false;
  } catch { /* the next page action explains the problem */ }
  setTimeout(pulse, document.hidden ? 8000 : 3000);
}
show();
pulse();
