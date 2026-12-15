// Exercise the named offline walkthrough using Firefox WebDriver BiDi.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

const dir = path.resolve(process.argv[2]);
const viewer = path.resolve(process.argv[3]);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'code2petri-firefox-'));
fs.writeFileSync(path.join(profile, 'user.js'), [
  'user_pref("network.offline", true);',
  'user_pref("network.manage-offline-status", false);',
  'user_pref("network.proxy.type", 1);',
  'user_pref("network.proxy.http", "127.0.0.1");',
  'user_pref("network.proxy.http_port", 9);',
  'user_pref("app.update.auto", false);'
].join('\n'));
const firefox = spawn(process.env.FIREFOX || '/Applications/Firefox.app/Contents/MacOS/firefox',
  ['--headless', '--no-remote', '--profile', profile, '--remote-debugging-port', '0', 'about:blank']);
let socket, pending = new Map(), nextId = 0, stderr = '';
const deadline = setTimeout(() => {
  console.error('Firefox walkthrough timed out', stderr);
  firefox.kill();
  process.exitCode = 1;
  if (socket) socket.close();
}, 60000);

function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, {resolve, reject});
    socket.send(JSON.stringify({id, method, params}));
  });
}

async function run(address) {
  socket = new WebSocket(address + '/session');
  await new Promise((resolve, reject) => {
    socket.onopen = resolve;
    socket.onerror = reject;
  });
  socket.onmessage = event => {
    const message = JSON.parse(event.data);
    const request = pending.get(message.id);
    if (!request) return;
    pending.delete(message.id);
    if (message.type === 'error') request.reject(Error(message.error + ': ' + message.message));
    else request.resolve(message.result);
  };
  const session = await send('session.new', {capabilities: {alwaysMatch: {}}});
  console.log(JSON.stringify({browser: session.capabilities, viewer, network: 'offline profile and proxy'}));
  const {contexts} = await send('browsingContext.getTree');
  const context = contexts[0].context;
  await send('browsingContext.navigate', {context, url: pathToFileURL(viewer).href, wait: 'complete'});

  async function evaluate(expression) {
    const result = await send('script.evaluate', {expression, target: {context}, awaitPromise: true});
    if (result.type !== 'success') throw Error(JSON.stringify(result));
    return result.result;
  }
  async function json(expression) {
    const result = await evaluate('(async()=>JSON.stringify(await (' + expression + ')))()');
    return JSON.parse(result.value);
  }
  const input = await evaluate('document.querySelector("#input-open-session")');
  async function open(file) {
    await send('input.setFiles', {context, element: {sharedId: input.sharedId}, files: [file]});
    await new Promise(resolve => setTimeout(resolve, 700));
  }
  const root = process.cwd();
  const cases = [
    [path.join(dir, 'pong.c2p'), 'game.py', 'Global Scope', 'Composite Petri Net'],
    [path.join(dir, 'dots-inlined.c2p'), 'rules.py', 'GameState.apply_move', 'Composite Petri Net'],
    [path.join(dir, 'dots-browser.c2p'), 'rules.py', 'GameState.apply_move', 'Petri Net'],
    [path.join(root, '.scratch/code2petri/exports/browser-checks/round08-repacked-20261214/dots-browser.html'), 'rules.py', 'GameState.apply_move', 'Petri Net'],
    [path.join(root, '.scratch/code2petri/exports/browser-checks/1dc8d060b56d74c31290bda3ab4f1fbe2b8ebc38/nested-session.json'), 'browser_cases.py', 'demo', null],
    [path.join(dir, 'cli-complete.pnml'), 'cli-complete.pnml', 'Unavailable', null],
    [path.join(dir, 'cli-incomplete.pnml'), 'cli-incomplete.pnml', 'Unavailable', null],
    [path.join(dir, 'external-paged.pnml'), 'external-paged.pnml', 'Unavailable', null]
  ];
  let build;
  for (const [file, filename, fn, title] of cases) {
    await open(file);
    const state = await json('({filename:document.querySelector("#info-filename").textContent, functionName:document.querySelector("#info-function-name").textContent, title:document.querySelector(".header-title").textContent, build:document.body.innerText.match(/Viewer Build: ([a-f0-9]+)/)[1], imported:document.querySelector("#info-imported-analysis").textContent, canvas:document.querySelectorAll("canvas").length, dialog:document.querySelector("#replace-session-dialog").open})');
    if (!build) build = state.build;
    if (state.build !== build || state.filename !== filename || state.functionName !== fn ||
        (title && state.title !== title) || !state.canvas || state.dialog) {
      throw Error('Unexpected viewer state: ' + JSON.stringify({file, state}));
    }
    console.log(JSON.stringify({fixture: file, state}));
  }
  const screenshot = await send('browsingContext.captureScreenshot', {context});
  fs.writeFileSync(path.join(dir, 'automated-firefox.png'), Buffer.from(screenshot.data, 'base64'));
  await send('session.end');
}

let started = false;
firefox.stderr.on('data', chunk => {
  stderr += chunk;
  const match = stderr.match(/WebDriver BiDi listening on (ws:\/\/[^\s]+)/);
  if (!match || started) return;
  started = true;
  run(match[1]).catch(error => {
    console.error(error);
    process.exitCode = 1;
  }).finally(() => {
    clearTimeout(deadline);
    if (socket) socket.close();
    firefox.kill();
  });
});
firefox.on('error', error => { console.error(error); clearTimeout(deadline); process.exitCode = 1; });
firefox.on('exit', () => {
  clearTimeout(deadline);
  if (!started) { console.error('Firefox exited before BiDi started:', stderr); process.exitCode = 1; }
  try { fs.rmSync(profile, {recursive: true, force: true}); } catch (_) {}
});
