// Every list of choices comes from the server's data model, so a new species, prop or shot shows up here by itself.
import { get } from './api.js';
import { words } from './dom.js';

let kept = null;
export const options = () => (kept ??= get('/options').catch((e) => { kept = null; throw e; }));
export const named = (list, none) => list.map((x) => [x, x ? words(x) : none ?? 'None']);
export const MUSIC = { auto: 'Follows the story', playful: 'Playful', gentle: 'Gentle', tense: 'Suspense', epic: 'Epic', wonder: 'Wonder', sad: 'Sad', triumph: 'Triumph', none: 'No music' };
export const DELIVERY = { '': 'Normal', whisper: 'Whispered', shout: 'Shouted', cry: 'Crying', laugh: 'Giggling', breathless: 'Out of breath', growl: 'Growled' };
