// Drives the real app in a real browser: write a story, build it, change it, render a preview, read the report.
// Start the studio with an empty data folder first, then: node tests/ui_flow.js [screenshot folder]
const { chromium } = require('playwright');
const base = process.env.ANIMORA_URL || 'http://127.0.0.1:8420', shots = process.argv[2];
const STORY = `Title: The Kite Rescue

SCENE 1: A windy hill (meadow, day, windy)
[Asha runs to Bobo]
Asha (excited): My kite is in the tree!
Bobo: Trees love kites!
[Bobo points to the right]
[Asha laughs]`;

(async () => {
  const b = await chromium.launch(), c = await b.newContext({ viewport: { width: 1360, height: 900 } }), g = await c.newPage(), errs = [];
  g.setDefaultTimeout(20000);
  g.on('pageerror', (e) => errs.push(e.message));
  g.on('console', (m) => m.type() === 'error' && errs.push(m.text()));
  const ok = (x, name) => { console.log(x ? 'ok  ' : 'FAIL', name); if (!x) process.exitCode = 1; };
  const snap = (n) => shots && g.screenshot({ path: `${shots}/flow_${n}.png` });
  const idle = () => g.waitForFunction(() => !document.querySelector('main .spin, main .skeleton'), null, { timeout: 60000 });
  const saved = () => g.waitForFunction(() => document.querySelector('#rail .foot')?.textContent === 'Saved');
  const open = async (p) => { await g.goto(base + p); await g.locator('main h1').waitFor(); await idle(); };

  await open('/new');
  await g.getByRole('button', { name: 'Create film' }).click();
  ok(await g.getByText('Give the film a title').isVisible(), 'an empty title is explained');
  await g.getByLabel('Title').fill('Kite test');
  await g.getByRole('button', { name: 'Create film' }).click();
  await g.waitForURL(/\/film\/.+\/story/);
  const film = '/film/' + g.url().match(/film\/([^/]+)/)[1];

  await g.getByLabel('Screenplay').fill('nothing here');
  await g.getByRole('button', { name: 'Build scenes' }).click();
  await g.getByText('No lines or actions were found').first().waitFor();
  ok(true, 'a story without lines is explained');
  await g.getByLabel('Screenplay').fill(STORY);
  await g.getByRole('button', { name: 'Build scenes' }).click();
  await g.getByText('New characters were designed: Asha, Bobo').waitFor();
  ok(true, 'scenes and characters are built');
  await g.getByRole('button', { name: 'Suggest', exact: true }).click();
  await g.waitForTimeout(800);
  const accept = g.getByRole('button', { name: 'Accept' }), n = await accept.count();
  await snap('story');
  if (n) {
    await accept.first().click();
    await g.waitForFunction((k) => [...document.querySelectorAll('button')].filter((x) => x.textContent === 'Accept').length < k, n);
  }
  ok(n > 0, `suggestions can be accepted (${n} offered)`);

  await g.getByPlaceholder('A small bear finds').fill('A goat wants the moon');
  await g.getByRole('button', { name: 'Write a draft' }).click();
  await g.getByRole('button', { name: 'Replace text' }).click();
  await g.waitForFunction(() => /goat/i.test(document.querySelector('.script').value));
  ok(true, 'a draft is written in the background');

  await open('/series');
  await g.getByLabel('Name of the series').fill('Kite Hill');
  await g.getByRole('button', { name: 'New series' }).click();
  await g.getByLabel('What is always true').fill('Kites can talk.');
  await g.getByRole('button', { name: 'Save series' }).click();
  await g.getByText('Saved.').first().waitFor();
  ok(true, 'a series can be described'); await snap('series');

  await open('/characters');
  await g.getByLabel('New character').fill('Raja');
  await g.getByLabel('What they are').fill('an old tiger');
  await g.getByRole('button', { name: 'Design' }).click();
  await g.getByLabel('Skeleton').waitFor();
  ok(await g.getByLabel('Skeleton').inputValue() === 'quadruped' && await g.getByLabel('Markings').first().inputValue() === 'stripes', 'a tiger gets four legs and stripes');
  await g.waitForTimeout(800); await snap('tiger');

  await open('/characters');
  await g.getByLabel('New character').fill('Dadu');
  await g.getByLabel('What they are').fill('an old man');
  await g.getByRole('button', { name: 'Design' }).click();
  const [model] = await Promise.all([g.waitForEvent('filechooser'), g.getByRole('button', { name: 'Add 3D model' }).click()]);
  await model.setFiles(`${__dirname}/assets/person.glb`);
  await g.getByRole('button', { name: 'I have the rights' }).click();
  await g.getByText('Skeleton with 19 bones.').waitFor({ timeout: 60000 });
  await g.getByLabel('Who made it').fill('Me'); await g.getByLabel('Licence').fill('My own work');
  await g.getByText('Bones', { exact: true }).click();
  ok(await g.getByLabel('Left forearm').inputValue() === 'mixamorig:LeftForeArm', 'an uploaded skeleton is matched by itself');
  await g.waitForTimeout(700);
  await g.getByRole('button', { name: 'Try it in a real scene' }).click();
  await g.getByAltText('Dadu in a test scene').waitFor({ timeout: 90000 });
  ok(true, 'an uploaded model acts in a real scene'); await g.getByAltText('Dadu in a test scene').scrollIntoViewIfNeeded(); await snap('model');

  await open(film + '/scenes');
  await g.getByLabel('Weather').selectOption('clear');
  await g.getByLabel('Asha. Use the arrow keys to move.').focus();
  await g.keyboard.press('ArrowLeft');
  await g.getByRole('button', { name: 'Add prop' }).click();
  await g.getByRole('button', { name: 'Add action' }).click();
  await g.waitForTimeout(300);
  await saved();
  await g.reload(); await g.locator('.prop').waitFor();
  ok(await g.getByLabel('Weather').inputValue() === 'clear' && await g.locator('.prop').count() === 1, 'scene changes survive a reload');
  await snap('scenes');

  await open(film + '/dialogue');
  await g.locator('.line textarea').first().fill('My kite is stuck in the tree!');
  await g.locator('.line select').first().selectOption('surprised');
  const wav = g.waitForResponse((r) => r.url().endsWith('.wav'));
  await g.locator('.line').first().getByRole('button', { name: 'Play' }).click();
  ok((await wav).status() === 200, 'a line can be heard');

  await open(film + '/board');
  await g.locator('.shot img').first().waitFor({ timeout: 60000 });
  await g.waitForTimeout(2000);
  ok(await g.locator('.shot').count() >= 2, 'the storyboard shows shots');
  await snap('board');
  await g.locator('.shot').first().click();
  await g.locator('img.big').waitFor();
  await g.getByLabel('Move').selectOption('orbit');
  await g.waitForTimeout(700); await idle();
  ok(await g.getByLabel('Move').inputValue() === 'orbit', 'a camera move can be changed');
  await snap('camera');

  await open(film + '/render');
  await g.getByLabel('Drawing').selectOption('anime');
  await g.getByRole('button', { name: 'Preview', exact: true }).click();
  await g.locator('main .bar').first().waitFor();
  await snap('rendering');
  await g.locator('main video').waitFor({ timeout: 100000 });
  ok(true, 'a preview film is made');
  await g.waitForTimeout(1000); await snap('render');
  await open(film + '/report');
  await g.getByText('Found by the inspector').waitFor();
  ok(true, 'the quality report opens'); await snap('report');
  await open(film + '/sound');
  await g.locator('.timeline .cue').first().waitFor();
  ok(await g.locator('.cue').count() > 5, 'the sound timeline shows real cues'); await snap('sound');
  await open(film + '/export');
  const dl = g.waitForEvent('download');
  await g.getByRole('link', { name: 'Film (MP4)' }).first().click();
  ok((await dl).suggestedFilename().endsWith('.mp4'), 'the film can be downloaded');
  await snap('export');

  await g.setViewportSize({ width: 390, height: 800 });
  for (const p of ['/', '/new', '/story', '/cast', '/scenes', '/camera', '/dialogue', '/sound', '/render', '/report', '/export', '/characters', '/series', '/system', '/about']) {
    await open(['/', '/new', '/characters', '/series', '/system', '/about'].includes(p) ? p : film + p);
    const over = await g.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (over > 0) ok(false, `${p} is ${over} px too wide for a phone`);
    if (p === '/scenes') await snap('phone');
  }
  const bad = errs.filter((e) => !/400/.test(e));
  ok(!bad.length, 'no errors in the browser console ' + bad.join(' | ').slice(0, 300));
  await b.close();
})().catch((e) => { console.error('FAIL', e.message); process.exit(1); });
