// Frame-stepped gameplay capture at a true 60fps using CDP virtual time.
// The VM cannot render 2560x1440 in real time, so MediaRecorder capture
// judders. Here each frame is advanced deterministically and screenshotted.
import { spawn } from 'node:child_process';
import fs from 'node:fs';

const CHROME = process.env.HOME + '/.cache/ms-playwright/chromium-1255/chrome-linux64/chrome';
const PORT = 9335;
const SECONDS = parseInt(process.argv[2] || '34');
const OUTDIR = process.argv[3] || '/tmp/frames60';
fs.mkdirSync(OUTDIR, { recursive: true });

const chrome = spawn(CHROME, [
  '--headless=new', `--remote-debugging-port=${PORT}`,
  '--no-first-run', '--disable-gpu', '--no-sandbox', '--disable-dev-shm-usage',
  '--autoplay-policy=no-user-gesture-required', 'about:blank',
], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws;
for (let i = 0; i < 50; i++) {
  try {
    const tabs = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
    if (tabs[0]?.webSocketDebuggerUrl) { ws = new WebSocket(tabs[0].webSocketDebuggerUrl); break; }
  } catch {}
  await sleep(300);
}
await new Promise(r => ws.onopen = r);
let id = 0; const pending = new Map();
ws.onmessage = e => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); }
};
const send = (method, params = {}) => new Promise(res => {
  const i = ++id; pending.set(i, res);
  ws.send(JSON.stringify({ id: i, method, params }));
});
const evalJs = async expr => {
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r?.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400));
  return r?.result?.value;
};
const key = async (code, type) => {
  await send('Input.dispatchKeyEvent', {
    type, code, key: code.replace('Key', '').toLowerCase(),
    windowsVirtualKeyCode: code.charCodeAt(3),
  });
};

await send('Page.enable');
// Manual virtual clock: rAF timestamps under CDP virtual time advance in
// real time, which fast-forwards the game's accumulator loop. Override
// rAF/performance.now so each captured frame is exactly one 60Hz step.
await send('Page.addScriptToEvaluateOnNewDocument', { source: `
  window.__vnow = 0;
  window.__rafQ = [];
  performance.now = () => window.__vnow;
  window.requestAnimationFrame = (cb) => { window.__rafQ.push(cb); return window.__rafQ.length; };
  window.__stepFrame = () => {
    window.__vnow += 1000 / 60;
    const q = window.__rafQ; window.__rafQ = [];
    for (const cb of q) cb(window.__vnow);
  };
` });
await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'http://127.0.0.1:8123/' });
await sleep(3500);
// bindInstant throttles by performance.now(); advance the manual clock
// past its window before each synthetic click.
await evalJs(`window.__vnow += 5000; document.querySelector('[data-diff="MASTER"]').click()`);
await sleep(200);
await evalJs(`window.__vnow += 1000; document.getElementById('btn-vs-ffa').click()`);
await sleep(300);
// Clean footage: hide touch buttons, top bar, and hints.
await evalJs(`(() => {
  const st = document.createElement('style');
  st.textContent = '#touch-layer, .top-bar, #rotate-hint { display: none !important; }';
  document.head.appendChild(st);
  return 'hidden';
})()`);

// Step the manual clock one 60fps frame at a time (see override above).

let seed = 11;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const held = new Set();
const setKey = async (code, down) => {
  if (down && !held.has(code)) { held.add(code); await key(code, 'keyDown'); }
  if (!down && held.has(code)) { held.delete(code); await key(code, 'keyUp'); }
};
// Action plan: list of [untilFrame, {code:down}] segments, aggressive P1.
let plan = [];
let planUntil = 0;
const totalFrames = SECONDS * 60;
for (let f = 0; f < totalFrames; f++) {
  if (f >= planUntil) {
    const r = rnd();
    const dur = 12 + Math.floor(rnd() * 30);
    planUntil = f + dur;
    const dir = rnd() < 0.5 ? 'KeyA' : 'KeyD';
    if (r < 0.30) plan = [[dir, true]];
    else if (r < 0.45) plan = [[dir, true], ['KeyL', true]];
    else if (r < 0.62) plan = [[dir, true], ['KeyW', true], ['KeyJ', f % 2 === 0]];
    else if (r < 0.78) plan = [['KeyJ', true]]; // charged slash (held)
    else if (r < 0.88) plan = [['KeyK', true]];
    else if (r < 0.95) plan = [[dir, true], ['KeyJ', true]];
    else plan = [['KeyU', true]];
    const want = new Set(plan.filter(([, d]) => d).map(([c]) => c));
    for (const c of [...held]) if (!want.has(c)) await setKey(c, false);
    for (const c of want) await setKey(c, true);
  }
  await evalJs(`window.__stepFrame()`);
  const shot = await send('Page.captureScreenshot', { format: 'jpeg', quality: 88 });
  fs.writeFileSync(`${OUTDIR}/f${String(f).padStart(5, '0')}.jpg`, Buffer.from(shot.data, 'base64'));
  if (f % 300 === 0) console.log('frame', f);
}
for (const c of [...held]) await setKey(c, false);
console.log('captured', totalFrames, 'frames to', OUTDIR);
chrome.kill();
process.exit(0);
