export class ApiError extends Error {
  constructor(message, status, code, id) { super(message); Object.assign(this, { status, code, id }); }
}
async function call(method, path, body, kind = 'json') {
  const headers = { 'X-Animora': '1' };
  let data;
  if (body instanceof FormData) data = body;
  else if (method !== 'GET' && method !== 'DELETE') { headers['Content-Type'] = 'application/json'; data = JSON.stringify(body ?? {}); }
  let res;
  try { res = await fetch('/api' + path, { method, headers, body: data }); }
  catch { throw new ApiError('Animora Studio is not answering. Check that its window is still open, then try again.', 0, 'OFFLINE'); }
  if (!res.ok) {
    const e = await res.json().catch(() => ({}));
    throw new ApiError((e.error ?? 'Something went wrong. Please try again.') + (res.status >= 500 && e.request_id ? ` (reference ${e.request_id})` : ''), res.status, e.code, e.request_id);
  }
  if (res.status === 204) return null;
  return kind === 'blob' ? res.blob() : res.json();
}
export const get = (p) => call('GET', p);
export const post = (p, b, kind) => call('POST', p, b, kind);
export const put = (p, b) => call('PUT', p, b);
export const del = (p) => call('DELETE', p);
export function upload(path, file) { const f = new FormData(); f.append('file', file, file.name || 'recording.webm'); return call('POST', path, f); }
