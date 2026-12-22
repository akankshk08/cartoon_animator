import { h, fill, clock, when } from '../lib/dom.js';
import { get, post } from '../lib/api.js';
import { button, check, select, slider } from '../lib/ui.js';
import { edit, flush, now } from '../lib/state.js';
import { MUSIC, options } from '../lib/options.js';
import { card, live, watch } from './jobs.js';

export default async function render() {
  const p = now.project, o = p.output, list = h('div.stack'), film = h('div.stack');
  const set = (k) => (v) => { edit(() => { o[k] = v; }); extra(); };
  const { presets } = await options(), more = h('div.fields'), size = h('div.fields'), hint = h('p.faint'), look = h('div.fields');
  function extra() {
    const q = presets.find((x) => x.id === o.quality), tall = q?.height ?? o.height;
    more.hidden = p.mode === '2d' || !!q; size.hidden = !!q; look.hidden = p.mode !== '2d';
    const px = o.aspect === '16:9' ? `${Math.round(tall * 16 / 9)} x ${tall}` : `${tall} x ${Math.round(tall * 16 / 9)}`;
    fill(hint, `${px} pixels, rendered at that size and never enlarged. `, q ? q.note : p.mode === '2d' ? '' : o.renderer === 'cycles' ? 'Path tracing gives the best light and takes seconds to minutes per frame. Preview first.' : 'Fast rendering uses the graphics chip and gives simpler light.');
  }
  let shown = null;
  async function films() {
    const { renders } = await get(`/projects/${p.id}/renders`), r = renders[0];
    if (r?.id === shown) return;
    shown = r?.id;
    fill(film, r ? [h('video', { controls: true, poster: `/api/renders/${r.id}/files/thumbnail.jpg`, preload: 'metadata', src: `/api/renders/${r.id}/files/film.mp4` }), h('div.row.end', {}, h('span.soft', {}, `${r.kind === 'film' ? 'Film' : 'Preview'}, ${clock(r.summary.duration_s)}, ${r.summary.native_resolution.join(' x ')}, ${when(r.created_at)}`), h('div.row', {}, h('span.tag', { class: r.status === 'passed' ? 'ok' : 'warn' }, r.status === 'passed' ? 'All checks passed' : 'Needs review'), h('a.btn.small', { href: `/film/${p.id}/report` }, 'Quality report'), h('a.btn.small', { href: `/film/${p.id}/export` }, 'Export')))]
      : h('div.empty', {}, h('h2', {}, 'No film yet'), h('p.soft', {}, 'A preview is small and quick. Make one before you render the finished film.')));
  }
  const w = watch(`/jobs?project=${p.id}&limit=6`, async (jobs) => { fill(list, jobs.map((j) => card(j, () => w.now()))); await films(); });
  const start = (kind) => async () => { await flush(); await post(`/projects/${p.id}/jobs`, { kind }); w.now(); };
  extra();
  const none = !p.scenes.some((s) => s.beats.length);
  return { leave: () => w.stop(), node: h('div.stack.big', {}, h('div.row.end', {}, h('h1', {}, 'Render'), h('div.row', {}, button('Preview', start('preview'), { disabled: none }), button('Render film', start('film'), { cls: 'go', disabled: none }))),
    none && h('p.note', {}, 'This film has no scenes yet. Build them on the Story page first.'),
    h('div.two', {}, h('div.stack', {}, film, list), h('section.sheet.stack', {}, h('h2', {}, 'Settings'),
      select('Style', [['2d', '2D Cartoon and Anime'], ['3d', '3D Cartoon'], ['cinematic', 'Cinematic']], p.mode, (v) => { edit(() => { p.mode = v; }); extra(); dispatchEvent(new Event('animora:refresh')); }),
      select('Quality', [...presets.map((x) => [x.id, x.name]), ['custom', 'My own settings']], o.quality, set('quality')), fill(size, select('Picture size', [[360, '360p'], [540, '540p'], [720, '720p'], [1080, '1080p'], [1440, '1440p'], [2160, '4K']], o.height, set('height'))),
      fill(look, select('Drawing', [['cartoon', 'Cartoon'], ['anime', 'Anime']], o.look, set('look'))),
      h('div.fields', {}, select('Movement', [['cartoon', 'Exaggerated cartoon'], ['grounded', 'Grounded, closer to real weight']], o.physics, set('physics')), select('Shape', [['16:9', 'Wide, 16:9'], ['9:16', 'Vertical, 9:16']], o.aspect, set('aspect')), select('Frames per second', [[24, '24'], [25, '25'], [30, '30']], o.fps, set('fps')), select('Language', [['en', 'English'], ['hi', 'Hindi'], ['kn', 'Kannada']], o.language, set('language')), select('Subtitles', [['off', 'Off'], ['soft', 'Can be switched on'], ['burned', 'Always visible']], o.subtitles, set('subtitles')), select('Music', Object.entries(MUSIC), o.music, set('music'))),
      fill(more, select('3D renderer', [['cycles', 'Path tracing, best light'], ['eevee', 'Fast, simpler light']], o.renderer, set('renderer')), slider('Light samples', o.samples, [4, 256, 4], set('samples'))), hint,
      check('For commercial use: stop if any licence is unresolved', o.commercial, set('commercial'))))) };
}
export { live };
