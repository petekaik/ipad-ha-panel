// Render gate for panel/ (bounded-home-agents notes in the private home repo). Serves index.html and a stub HA WebSocket from fixture.json:
// nothing reaches the live house. Per viewport: zero page errors, no horizontal overflow on any tab, no request to
// another origin, no call_service unless the step means to send one, first render within budget.
import { chromium } from 'playwright';
import { readFileSync } from 'node:fs';

const RENDER_MS = 800;    // performance.now() when the first build finished; hard budget, only a human raises it
const html = readFileSync(process.env.PANEL_DIR ? process.env.PANEL_DIR + '/index.html' : new URL('../panel/index.html', import.meta.url), 'utf8');
const notes = readFileSync(process.env.PANEL_DIR ? process.env.PANEL_DIR + '/muutokset.json' : new URL('../panel/muutokset.json', import.meta.url), 'utf8');
const fx = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'));
const ORIGIN = 'http://panel.test';
const VIEWPORTS = [[1024, 768], [768, 1024], [375, 812]];
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64');
const fail = [];

async function run([w, h]) {
  const tag = `${w}x${h}`;
  const browser = await chromium.launch();
  try { await steps(browser, tag, w, h); } finally { await browser.close(); }
}
async function steps(browser, tag, w, h) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, hasTouch: true });
  page.setDefaultTimeout(5000);
  const errors = [], calls = [], external = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('dialog', (d) => d.dismiss());
  await page.addInitScript(() => localStorage.setItem('panel-auth', JSON.stringify({ access_token: 'test', expires: Date.now() + 1e9 })));
  await page.route('**/*', (route) => {
    const u = new URL(route.request().url());
    if (u.origin !== ORIGIN) { external.push(u.href); return route.abort(); }
    if (u.pathname === '/local/panel/index.html') return route.fulfill({ contentType: 'text/html', body: html });
    if (u.pathname === '/local/panel/muutokset.json') return route.fulfill({ contentType: 'application/json', body: notes });
    if (u.pathname.endsWith('version.json')) return route.fulfill({ contentType: 'application/json', body: '{"v":"dev"}' });
    if (u.pathname.startsWith('/api/camera_proxy')) return route.fulfill({ contentType: 'image/png', body: PNG });
    return route.fulfill({ status: 404, body: '' });
  });
  await page.routeWebSocket(ORIGIN.replace('http', 'ws') + '/api/websocket', (ws) => {
    const reply = (m, result) => ws.send(JSON.stringify({ id: m.id, type: 'result', success: true, result }));
    ws.send(JSON.stringify({ type: 'auth_required' }));
    ws.onMessage((raw) => {
      const m = JSON.parse(raw);
      if (m.type === 'auth') ws.send(JSON.stringify({ type: 'auth_ok' }));
      else if (m.type === 'ping') ws.send(JSON.stringify({ id: m.id, type: 'pong' }));
      else if (m.type === 'call_service') { calls.push(m.domain + '.' + m.service); reply(m, { context: {} }); }
      else if (m.type === 'auth/current_user') reply(m, { name: 'Testi', is_admin: false });
      else if (m.type === 'subscribe_events') reply(m, null);
      else if (fx[m.type]) reply(m, fx[m.type]);
      else ws.send(JSON.stringify({ id: m.id, type: 'result', success: false, error: { message: 'stub: ' + m.type } }));
    });
  });

  await page.goto(ORIGIN + '/local/panel/index.html');
  await page.waitForSelector('#main .card', { timeout: 10000 });
  const boot = await page.evaluate(() => tq.filter((e) => e[1] === 'boot')[0]);
  if (!boot) fail.push(`${tag}: no boot telemetry`);
  else if (boot[2] > RENDER_MS) fail.push(`${tag}: first render ${boot[2]} ms > budget ${RENDER_MS} ms`);

  const overflow = async (where) => {
    const o = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    if (o[0] > o[1]) fail.push(`${tag} ${where}: horizontal overflow ${o[0]} > ${o[1]}`);
  };
  const tabs = await page.$$('#tabs .tab');
  for (let i = 0; i < tabs.length; i++) {
    await tabs[i].click();
    await overflow('tab ' + (await tabs[i].textContent()));
  }
  if (calls.length) fail.push(`${tag}: browsing tabs sent ${calls.join(', ')}`);

  // swipe: a sideways drag changes the floor (wrapping), a vertical or short slow drag does not; nothing left behind
  const cdp = await page.context().newCDPSession(page);
  const drag = async (x0, y0, x1, y1, stepMs) => {
    const pt = (x, y) => [{ x, y }];
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: pt(x0, y0) });
    for (let i = 1; i <= 8; i++) {
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: pt(x0 + (x1 - x0) * i / 8, y0 + (y1 - y0) * i / 8) });
      await page.waitForTimeout(stepMs);
    }
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await page.waitForTimeout(450);
  };
  const selTab = () => page.evaluate(() => document.querySelector('#tabs .tab.sel').textContent);
  const names = await Promise.all(tabs.map((t) => t.textContent()));
  const y = Math.round(h * 0.6);
  await drag(w * 0.8, y, w * 0.2, y, 16);
  if ((await selTab()) !== names[0]) fail.push(`${tag}: swipe left from the last tab did not wrap to ${names[0]}`);
  await drag(w * 0.2, y, w * 0.8, y, 16);
  if ((await selTab()) !== names[names.length - 1]) fail.push(`${tag}: swipe right did not go back to ${names[names.length - 1]}`);
  await drag(w * 0.5, h * 0.8, w * 0.55, h * 0.3, 16);
  if ((await selTab()) !== names[names.length - 1]) fail.push(`${tag}: a vertical drag changed the tab`);
  await drag(w * 0.5, y, w * 0.4, y, 60);
  if ((await selTab()) !== names[names.length - 1]) fail.push(`${tag}: a short slow drag changed the tab`);
  const left = await page.evaluate(() => [document.querySelectorAll('main').length, $('main').style.transform, $('main').style.opacity]);
  if (left[0] !== 1 || left[1] || left[2]) fail.push(`${tag}: swipe left residue ${JSON.stringify(left)}`);
  await overflow('after swipes');
  if (calls.length) fail.push(`${tag}: swiping sent ${calls.join(', ')}`);

  // detail sheet opens and closes without a service call
  await tabs[0].click();
  const more = await page.$('#main .t.hasmore:not(.na) .more');
  if (!more) fail.push(`${tag}: no tile with a detail sheet`);
  else {
    await more.click();
    if (!(await page.isVisible('#detail'))) fail.push(`${tag}: ⋯ did not open the detail sheet`);
    await overflow('detail sheet');
    await page.click('#detail .x');
    if (calls.length) fail.push(`${tag}: opening a sheet sent ${calls.join(', ')}`);
  }
  // release notes open behind ⓘ and list at least one entry, without a service call
  await page.click('#rel');
  await page.waitForSelector('#detail .rnote b');
  await overflow('release notes');
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-${tag}.png` });   // SHOT=/dir/name: look at it
  await page.click('#detail .x');
  if (calls.length) fail.push(`${tag}: release notes sent ${calls.join(', ')}`);
  // an intended tap: exactly one toggle reaches the stub
  const tile = await page.$('#main .t:not(.na):not(.lock) .n');
  if (!tile) fail.push(`${tag}: no toggle tile`);
  else {
    await tile.click();
    await page.waitForTimeout(100);
    if (calls.join() !== 'homeassistant.toggle') fail.push(`${tag}: tile tap sent [${calls.join(', ')}], want one toggle`);
    calls.length = 0;
  }
  // telemetry flush is the one other call the panel makes on its own
  await page.evaluate(() => flush());
  await page.waitForTimeout(100);
  if (calls.join() !== 'script.paneeli_telemetria') fail.push(`${tag}: flush sent [${calls.join(', ')}]`);

  if (errors.length) fail.push(`${tag}: page errors: ${errors.join(' | ')}`);
  if (external.length) fail.push(`${tag}: requests to other origins: ${external.join(', ')}`);
  console.log(`${tag}: render ${boot && boot[2]} ms, ${tabs.length} tabs`);
}

for (const v of VIEWPORTS) await run(v).catch((e) => fail.push(`${v.join('x')}: ${e.message.split('\n')[0]}`));
if (fail.length) { console.error('PANEL RENDER FAILED\n- ' + fail.join('\n- ')); process.exit(1); }
console.log('panel render ok');
