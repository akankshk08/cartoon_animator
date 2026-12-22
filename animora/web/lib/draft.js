// Watches a draft that a writer makes in the background. Leaving the page does not stop it; the Stop button does.
import { del, get } from './api.js';
import { fill, h } from './dom.js';
import { button, meter } from './ui.js';

export async function follow(base, draft, box) {
  let stopped = false, d = draft;
  try {
    while (d.status === 'writing' && !stopped) {
      fill(box, meter(d.fraction), h('div.row.end', {}, h('span.faint', { role: 'status' }, h('span.spin'), ` ${d.stage}. A model on this computer needs a few minutes.`), base.startsWith('/projects') && button('Stop', async () => { stopped = true; await del(`${base}/drafts/${d.id}`); }, { cls: 'quiet small' })));
      await new Promise((r) => setTimeout(r, d.fraction ? 1500 : 250));
      if (!stopped) d = await get(`${base}/drafts/${d.id}`);
    }
  } finally { fill(box); }
  if (d.status === 'failed') throw new Error(d.error);
  return stopped ? null : d.result;
}
