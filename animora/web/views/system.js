import { h, fill } from '../lib/dom.js';
import { get } from '../lib/api.js';
import { meter } from '../lib/ui.js';

const LOOK = { working: ['ok', 'Working'], optional: ['pencil', 'Optional'], experimental: ['warn', 'Experimental'], unavailable: ['', 'Not installed'], incompatible: ['bad', 'Not for this computer'] };
export default async function system() {
  const live = h('div.grid');
  let on = true;
  async function tick() {
    if (!on) return;
    try {
      const { machine: m, limits: l, data_folder: d } = await get('/system');
      const mem = 1 - m.memory_free_gb / m.memory_gb;
      fill(live, h('div.sheet.stack.tight', {}, h('h3', {}, 'Memory'), meter(mem, m.memory_free_gb < l.memory_gb ? 'bad' : 'ok'), h('p.soft', {}, `${m.memory_free_gb} GB free of ${m.memory_gb} GB. Rendering starts only with ${l.memory_gb} GB free.`)),
        h('div.sheet.stack.tight', {}, h('h3', {}, 'Disk'), h('p.soft', { class: m.disk_free_gb < l.disk_gb ? 'danger' : '' }, `${m.disk_free_gb} GB free. Rendering starts only with ${l.disk_gb} GB free.`), h('p.faint.path', {}, `Films are kept in ${d}`)),
        h('div.sheet.stack.tight', {}, h('h3', {}, 'Machine'), h('p.soft', {}, `${m.system} ${m.version}, ${m.chip}, ${m.cores} cores`), h('p.soft', {}, `Graphics: ${m.accelerator}`)));
    } catch { /* shown by the next page action */ }
    setTimeout(tick, 4000);
  }
  await tick();
  const caps = h('div.scroll', {}, h('p.soft', {}, 'Testing the engines'));
  get('/capabilities').then(({ capabilities: c }) => fill(caps, h('table', {}, h('thead', {}, h('tr', {}, ['Engine', 'State', 'Used for', 'Details'].map((x) => h('th', {}, x)))), h('tbody', {}, c.map((x) => h('tr', {}, h('td', {}, h('b', {}, x.name)), h('td', {}, h('span.tag', { class: LOOK[x.status][0] }, LOOK[x.status][1])), h('td.soft', {}, x.role), h('td.soft.path', {}, x.detail))))))).catch((e) => fill(caps, h('p.soft', {}, e.message)));
  return { node: h('div.stack.big', {}, h('h1', {}, 'This computer'), live, h('section.stack', {}, h('h2', {}, 'Engines'), caps)), leave: () => { on = false; } };
}
