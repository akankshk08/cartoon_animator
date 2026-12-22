// Your own character: a rigged 3D model for 3D films, or a drawing cut into layers for 2D films.
import { h, fill, words } from '../lib/dom.js';
import { del, post, put, upload } from '../lib/api.js';
import { ask, button, oops, pick, select, slider, text, toast } from '../lib/ui.js';

const PARTS = [['body', 'Body', true], ['head', 'Head, without eyes and mouth', true], ['near_arm', 'Near upper arm'], ['near_forearm', 'Near forearm and hand'], ['far_arm', 'Far upper arm'], ['far_forearm', 'Far forearm and hand'], ['near_leg', 'Near thigh'], ['near_shin', 'Near shin and foot'], ['far_leg', 'Far thigh'], ['far_shin', 'Far shin and foot'], ['tail', 'Tail'],
  ['eyes_open', 'Eyes open'], ['eyes_closed', 'Eyes closed'], ['mouth_closed', 'Mouth closed'], ['mouth_small', 'Mouth a little open'], ['mouth_open', 'Mouth wide open'], ['mouth_round', 'Mouth round, for "oo"']];
const JOINTS = { hips: 'Hips', chest: 'Chest', neck: 'Neck', head: 'Head', jaw: 'Jaw', l_sho: 'Left upper arm', l_elb: 'Left forearm', l_hand: 'Left hand', r_sho: 'Right upper arm', r_elb: 'Right forearm', r_hand: 'Right hand', l_hip: 'Left thigh', l_knee: 'Left shin', l_foot: 'Left foot', r_hip: 'Right thigh', r_knee: 'Right shin', r_foot: 'Right foot' };
const rights = () => ask('Do you have the rights to this work?', 'Confirm only if you made it, or its licence allows commercial use. Without this, films with this character cannot be exported for commercial use.', 'I have the rights');

function tryout(c, mode) {
  const out = h('div.stack.tight', { 'aria-live': 'polite' });
  return h('div.stack.tight', {}, button('Try it in a real scene', async () => {
    fill(out, h('p.soft', {}, h('span.spin'), ' Rendering one frame with the film engine…'));
    try {
      const u = URL.createObjectURL(await post(`/characters/${c.id}/try/${mode}`, {}, 'blob'));
      fill(out, h('img.portrait', { src: u, alt: `${c.name} in a test scene`, onload: () => URL.revokeObjectURL(u) }));
    } catch (e) { fill(out); oops(e); }
  }), out);
}
const credits = (x, off, save) => [text('Who made it', x.author, (v) => { x.author = v; save(); }, { disabled: off, max: 200 }), text('Licence', x.licence, (v) => { x.licence = v; save(); }, { disabled: off, max: 200, placeholder: 'My own work, CC BY 4.0, bought from…' })];

function facts(m) {
  const f = m.facts, missing = Object.keys(JOINTS).filter((j) => !['jaw', 'chest', 'neck'].includes(j) && !m.bones[j]);
  const mouth = { shapes: 'The mouth moves with the face shapes in the file.', jaw: 'The mouth moves with the jaw bone.', none: 'This file has no jaw bone and no mouth shapes, so its lips cannot move when it speaks.' }[f.mouth];
  return [h('p.soft', {}, `${f.faces.toLocaleString()} faces. ${f.rigged ? `Skeleton with ${f.bone_names.length} bones. ${mouth}` : 'No skeleton: the model moves as one solid figure, without walking legs or a moving mouth. For full acting, add a skeleton in Blender or with a rigging tool, then upload it again.'}`),
    f.rigged && missing.length > 0 && h('p.note.warn', {}, `Choose the bone for: ${missing.map((j) => JOINTS[j].toLowerCase()).join(', ')}. Without it, that part stays still.`),
    f.lost_textures > 0 && h('p.note.warn', {}, `${f.lost_textures} pictures used by this model are not inside the file. Pack them into the file and upload it again, or parts will be pink.`)];
}

export function ownModel(c, { reload }) {
  const off = c.locked, m = c.model, a = c.art;
  let t = null;
  const later = (go) => { clearTimeout(t); t = setTimeout(() => go().catch(oops), 500); };
  const saveModel = () => later(() => put(`/characters/${c.id}/model`, { bones: m.bones, turn: m.turn, scale: m.scale, licence: m.licence, author: m.author }));
  const saveArt = () => later(() => put(`/characters/${c.id}/layers`, { faces: a.faces, licence: a.licence, author: a.author }));
  const model = h('div.stack', {}, h('h3', {}, 'Your own 3D model'), !m && h('p.soft', {}, 'For 3D and cinematic films. Use a GLB, FBX or BLEND file with a skeleton, up to 100 MB. The app matches the bones and plays the same performance on your model.'),
    m && facts(m),
    m?.facts.rigged && h('details', {}, h('summary', {}, 'Bones'), h('div.fields', {}, Object.entries(JOINTS).map(([j, n]) => select(n, [['', 'None'], ...m.facts.bone_names.map((b) => [b, b])], m.bones[j] || '', (v) => { if (v) m.bones[j] = v; else delete m.bones[j]; saveModel(); }, { disabled: off })))),
    m && h('div.fields', {}, slider('Turn', m.turn, [-180, 180, 5], (v) => { m.turn = v; saveModel(); }, { show: (v) => `${v}°`, disabled: off }), slider('Size', m.scale, [.5, 2, .05], (v) => { m.scale = v; saveModel(); }, { show: (v) => `${Math.round(v * 100)}%`, disabled: off })),
    m && credits(m, off, saveModel), m && tryout(c, '3d'),
    !off && h('div.row', {}, button(m ? 'Replace model' : 'Add 3D model', () => pick('.glb,.fbx,.blend', async (f) => { const ok = await rights(); toast('Reading the model. This takes up to a minute.'); await upload(`/characters/${c.id}/model?rights=${ok}`, f); reload(); }), { cls: 'small' }),
      m && button('Remove', async () => { if (await ask('Remove this model?', 'The character is drawn by the app again.', 'Remove', true)) { await del(`/characters/${c.id}/model`); reload(); } }, { cls: 'quiet small' })));
  const row = ([p, n, need]) => h('div.row', {}, h('span.grow', {}, n, need && h('span.faint', {}, ' needed')), h('span.faint', {}, a?.parts.includes(p) ? 'Added' : ''),
    !off && button(a?.parts.includes(p) ? 'Replace' : 'Add', () => pick('image/png,image/webp', async (f) => { const ok = c.rights_confirmed || await rights(); await upload(`/characters/${c.id}/layers/${p}?rights=${ok}`, f); reload(); }), { cls: 'quiet small', title: `${n}: choose picture` }));
  const ready = a && ['body', 'head'].every((p) => a.parts.includes(p));
  const art = h('div.stack', {}, h('h3', {}, 'Your own drawing'), h('p.soft', {}, 'For 2D and anime films. Draw the character from the side on one canvas and export each body part as a transparent PNG of the same size. Let the parts overlap a little at the joints. The figure turns left and right; it has no front or back view.'),
    h('details', { open: !!a }, h('summary', {}, a ? `Layers (${a.parts.length})` : 'Add layers'), PARTS.map(row)),
    a && select('The drawing looks', [['right', 'To the right'], ['left', 'To the left']], a.faces, (v) => { a.faces = v; saveArt(); }, { disabled: off }),
    a && credits(a, off, saveArt), ready && tryout(c, '2d'),
    a && !off && button('Remove drawing', async () => { if (await ask('Remove this drawing?', 'All its layers are deleted and the app draws the character again.', 'Remove', true)) { await del(`/characters/${c.id}/layers`); reload(); } }, { cls: 'quiet small' }));
  return h('div.sheet.stack', {}, model, art);
}
