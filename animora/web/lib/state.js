// The open project. Every edit is kept on this page first, then saved a moment later.
import { get, put } from './api.js';
import { oops, toast } from './ui.js';

export const now = { id: null, project: null, revision: 0, characters: [] };
let timer = null, saving = null, dirty = false;
const hear = new Set();
export const onSave = (f) => { hear.add(f); return () => hear.delete(f); };
const tell = (x) => hear.forEach((f) => f(x));

export function adopt(d) { Object.assign(now, { id: d.project.id, project: d.project, revision: d.revision, characters: d.characters }); dirty = false; clearTimeout(timer); tell('Saved'); }
export async function open(id, fresh = false) {
  if (now.id !== id || fresh) { await flush().catch(() => {}); adopt(await get(`/projects/${id}`)); }
  return now.project;
}
export function edit(change) {
  change?.(now.project);
  dirty = true;
  tell('Saving');
  clearTimeout(timer);
  timer = setTimeout(() => flush().catch(() => {}), 600);
}
export async function flush() {
  clearTimeout(timer);
  if (saving) await saving.catch(() => {});
  if (!dirty) return;
  dirty = false;
  saving = put(`/projects/${now.id}`, { revision: now.revision, project: now.project }).then((r) => { now.revision = r.revision; tell('Saved'); });
  try { await saving; } catch (e) {
    dirty = true;
    tell('Not saved');
    if (e.code === 'CONFLICT') toast(e.message, { bad: true, action: 'Reload', run: () => location.reload() });
    else oops(e);
    throw e;
  } finally { saving = null; }
}
export const person = (id) => now.characters.find((c) => c.id === id);
export const nameOf = (id) => person(id)?.name ?? 'Unknown';
export const newId = (p) => `${p}_${crypto.randomUUID().replaceAll('-', '').slice(0, 10)}`;
addEventListener('beforeunload', (e) => { if (dirty) { flush().catch(() => {}); e.preventDefault(); } });
