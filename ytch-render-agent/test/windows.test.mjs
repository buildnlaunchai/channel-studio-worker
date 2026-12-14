// Windows (and the Mac service) without a Windows machine: the paths, the tar and npm the agent runs,
// the Task Scheduler task and its PowerShell loop, the GPU name, launchctl's "Bootstrap failed: 5",
// and what `status` says about the agent running here. (Untested on a real PC: see README.md › Windows.)
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { localState, paths } from '../lib/config.mjs';
import { ensureRemotion, npmCommand } from '../lib/remotion.mjs';
import { nvencArgs, remotionRoot, renderPlan } from '../lib/render.mjs';
import { applyServicePlan, servicePlan, stableNode, windowsScript, windowsTaskXml, windowsUser } from '../lib/service.mjs';
import { pickWindowsGpu } from '../lib/system.mjs';
import { tarCommand } from '../lib/util.mjs';
import { SPEC } from './helpers.mjs';

const WIN_DIR = 'C:\\Users\\Zahid O\'Neil\\AppData\\Roaming\\channel-studio-render-agent';
const WIN_NODE = 'C:\\Program Files\\nodejs\\node.exe';
const WIN_SCRIPT = 'C:\\Users\\Zahid O\'Neil\\ytch-render-agent\\bin\\agent.mjs';

test('Windows paths: every file the agent uses is under %APPDATA%, with backslashes', () => {
  const p = paths(WIN_DIR, 'win32');
  assert.equal(p.token, `${WIN_DIR}\\token`);
  assert.equal(p.logs, `${WIN_DIR}\\logs`);
  assert.equal(p.state, `${WIN_DIR}\\state.json`);
});

test('Windows render: the command lines use Windows paths (C:\\…), the NVENC input too', () => {
  const cli = `${WIN_DIR}\\remotion\\4.0.543\\node_modules\\@remotion\\cli\\remotion-cli.js`;
  const p = renderPlan({ spec: SPEC, bundleDir: `${WIN_DIR}\\jobs\\j1\\bundle`, workDir: `${WIN_DIR}\\jobs\\j1`, out: `${WIN_DIR}\\jobs\\j1\\out.mp4`,
    platform: 'win32', cpus: 16, nvenc: false, cli, node: WIN_NODE });
  const a = p.steps[0].args;
  assert.equal(a[2], `${WIN_DIR}\\jobs\\j1\\bundle\\site`);
  assert.equal(a[4], `${WIN_DIR}\\jobs\\j1\\video.mp4`);
  assert.ok(a.includes(`--config=${WIN_DIR}\\jobs\\j1\\ytch-agent.config.js`));
  assert.ok(!a.join(' ').includes('/'), 'no forward slash in any Windows path');
  assert.equal(p.steps[0].cwd, `${WIN_DIR}\\remotion\\4.0.543`, 'Remotion runs in its install folder');
  assert.equal(remotionRoot(cli, 'win32'), `${WIN_DIR}\\remotion\\4.0.543`);
  assert.ok(p.steps[1].args.includes(`${WIN_DIR}\\jobs\\j1\\bundle\\audio.wav`));
  const n = nvencArgs({ spec: SPEC, framesDir: `${WIN_DIR}\\jobs\\j1\\frames`, files: ['frame_000.jpeg'], audio: null, out: 'o.mp4', platform: 'win32' });
  assert.ok(n.includes(`${WIN_DIR}\\jobs\\j1\\frames\\frame_%03d.jpeg`));
});

test('Windows tar: always System32\\tar.exe (never a GNU tar from Git that reads C: as a host)', () => {
  assert.equal(tarCommand({ platform: 'win32', env: { SystemRoot: 'C:\\Windows' }, exists: () => true }), 'C:\\Windows\\System32\\tar.exe');
  assert.equal(tarCommand({ platform: 'win32', env: { SystemRoot: 'C:\\Windows' }, exists: () => false }), 'tar', 'Windows before 1803: whatever tar there is');
  assert.equal(tarCommand({ platform: 'darwin' }), 'tar');
});

test('Windows npm: node.exe runs npm-cli.js (no shell, no npm.cmd quoting); npm.cmd only when it is missing', async () => {
  const cli = 'C:\\Program Files\\nodejs\\node_modules\\npm\\bin\\npm-cli.js';
  assert.deepEqual(npmCommand({ platform: 'win32', execPath: WIN_NODE, exists: (f) => f === cli }), { cmd: WIN_NODE, pre: [cli], shell: false });
  assert.deepEqual(npmCommand({ platform: 'win32', execPath: WIN_NODE, exists: () => false }), { cmd: 'npm.cmd', pre: [], shell: true });
  assert.deepEqual(npmCommand({ platform: 'darwin', exists: () => false }), { cmd: 'npm', pre: [], shell: false });
  // a LaunchAgent's bare PATH: the npm next to this node, run by this node
  assert.deepEqual(npmCommand({ platform: 'darwin', execPath: '/Users/z/.nvm/versions/node/v20.11.0/bin/node', exists: () => true }),
    { cmd: '/Users/z/.nvm/versions/node/v20.11.0/bin/node', pre: ['/Users/z/.nvm/versions/node/v20.11.0/lib/node_modules/npm/bin/npm-cli.js'], shell: false });
  // ensureRemotion on Windows runs what npmCommand says (here node.exe has no npm-cli.js next to it: npm.cmd via the shell).
  // A Windows cache folder on a Mac is a relative name ("C:\\…"): made inside a temp folder, never in the repo.
  const root = mkdtempSync(join(tmpdir(), 'rem-'));
  const calls = [];
  const before = process.cwd();
  process.chdir(root);
  try {
    await assert.rejects(ensureRemotion({ version: '4.0.543', cacheRoot: `${WIN_DIR}\\remotion`, platform: 'win32', execPath: WIN_NODE,
      runFn: async (cmd, args, o) => { calls.push({ cmd, args, o }); return { code: 0, tail: '' }; } }), /could not install Remotion/);
  } finally { process.chdir(before); }
  assert.equal(calls[0].o.cwd, `${WIN_DIR}\\remotion\\4.0.543`, 'npm runs in the Windows cache folder');
  assert.equal(calls[0].cmd, 'npm.cmd');
  assert.equal(calls[0].o.shell, true);
  assert.ok(calls[0].args.includes('@remotion/cli@4.0.543'));
});

test('Windows GPU name: the real adapter, not Microsoft Basic Display', () => {
  assert.equal(pickWindowsGpu('Microsoft Basic Display Adapter\r\nNVIDIA GeForce RTX 4070\r\n'), 'NVIDIA GeForce RTX 4070');
  assert.equal(pickWindowsGpu('Intel(R) UHD Graphics 770\r\nAMD Radeon RX 7800 XT\r\n'), 'AMD Radeon RX 7800 XT');
  assert.equal(pickWindowsGpu('Intel(R) Iris(R) Xe Graphics\r\n'), 'Intel(R) Iris(R) Xe Graphics');
  assert.equal(pickWindowsGpu(''), null);
});

test('Windows task: at logon for this user only, no 3-day limit, also on battery, restarts, hidden PowerShell', () => {
  const x = windowsTaskXml({ dir: WIN_DIR, user: 'ZAHID-PC\\Zahid' });
  for (const s of ['<LogonTrigger>', '<UserId>ZAHID-PC\\Zahid</UserId>', '<LogonType>InteractiveToken</LogonType>', '<RunLevel>LeastPrivilege</RunLevel>',
    '<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>', '<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>',
    '<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>', '<RestartOnFailure>', '<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>',
    '<Command>powershell.exe</Command>', '-WindowStyle Hidden -ExecutionPolicy Bypass -File']) assert.ok(x.includes(s), s);
  assert.ok(x.includes(`-File "${WIN_DIR}\\run-agent.ps1"</Arguments>`), 'the script path is quoted (spaces)');
  assert.ok(windowsTaskXml({ dir: 'C:\\A&B', user: 'u' }).includes('C:\\A&amp;B\\run-agent.ps1'), 'and XML-escaped');
  assert.ok(!/ytra_/.test(x));
  assert.equal(windowsUser({ USERDOMAIN: 'ZAHID-PC', USERNAME: 'Zahid' }), 'ZAHID-PC\\Zahid');
});

test('Windows loop script: quotes every path (spaces, apostrophes), logs through the agent, stops after a revoked token', () => {
  const s = windowsScript({ node: WIN_NODE, script: WIN_SCRIPT, dir: WIN_DIR });
  assert.ok(s.includes(`$env:YTCH_AGENT_HOME = 'C:\\Users\\Zahid O''Neil\\AppData\\Roaming\\channel-studio-render-agent'`), 'PowerShell single quotes doubled');
  assert.ok(s.includes(`& 'C:\\Program Files\\nodejs\\node.exe' 'C:\\Users\\Zahid O''Neil\\ytch-render-agent\\bin\\agent.mjs' start`));
  assert.ok(s.includes(`$env:YTCH_AGENT_LOG = '${WIN_DIR.replace(/'/g, "''")}\\logs\\agent.log'`));
  assert.ok(s.includes('if ($LASTEXITCODE -eq 4)') && s.includes('Start-Sleep -Seconds 15'));
  assert.ok(!/[>]{1,2}\s*'/.test(s), 'no PowerShell redirection (5.1 would write UTF-16 into the log)');
  assert.ok(s.includes('\r\n'), 'CRLF line ends');
  // Balanced quotes on every line (a cheap syntax check without PowerShell).
  for (const line of s.split('\r\n')) assert.equal((line.replace(/''/g, '').match(/'/g) || []).length % 2, 0, line);
});

test('Windows install plan: writes the script and a UTF-16 task XML, stops an old copy, creates and runs the task', () => {
  const p = servicePlan({ action: 'install', platform: 'win32', node: WIN_NODE, script: WIN_SCRIPT, dir: WIN_DIR, env: { USERDOMAIN: 'PC', USERNAME: 'z' } });
  assert.deepEqual(p.files.map((f) => f.path), [`${WIN_DIR}\\run-agent.ps1`, `${WIN_DIR}\\channel-studio-render-agent-task.xml`]);
  assert.equal(p.files[1].encoding, 'utf16le');
  assert.ok(p.files[1].content.startsWith('\ufeff<?xml version="1.0" encoding="UTF-16"?>'));
  assert.deepEqual(p.commands, [['schtasks', '/End', '/TN', 'channel-studio-render-agent'],
    ['schtasks', '/Create', '/F', '/TN', 'channel-studio-render-agent', '/XML', `${WIN_DIR}\\channel-studio-render-agent-task.xml`], ['schtasks', '/Run', '/TN', 'channel-studio-render-agent']]);
  assert.ok(p.killAgent);
  const u = servicePlan({ action: 'uninstall', platform: 'win32', script: WIN_SCRIPT, dir: WIN_DIR });
  assert.deepEqual(u.commands[1], ['schtasks', '/Delete', '/F', '/TN', 'channel-studio-render-agent']);
  assert.deepEqual(u.ignoreFailure, [0, 1], 'uninstall twice is fine');
  assert.ok(u.killAgent);
});

test('the task XML file on disk is UTF-16 LE with a byte-order mark (schtasks /XML needs it)', () => {
  const dir = mkdtempSync(join(tmpdir(), 'svc-'));
  const p = servicePlan({ action: 'install', platform: 'win32', node: WIN_NODE, script: WIN_SCRIPT, dir: WIN_DIR, env: {} });
  const files = p.files.map((f, i) => ({ ...f, path: join(dir, `f${i}`) }));
  const ran = [];
  let killed = 0;
  applyServicePlan({ ...p, files }, { print: () => {}, spawnFn: (c, a) => { ran.push([c, ...a]); return { status: 0 }; }, sleepFn: () => {}, killAgent: () => { killed++; } });
  const b = readFileSync(files[1].path);
  assert.deepEqual([b[0], b[1]], [0xff, 0xfe]);
  assert.ok(b.toString('utf16le').includes('<Task version="1.2"'));
  assert.equal(killed, 1, 'an old copy is stopped first');
  assert.equal(ran.length, 3);
});

test('macOS: "Bootstrap failed: 5" waits 3 s and tries again (twice), then says what to do', () => {
  const p = servicePlan({ action: 'install', platform: 'darwin', node: '/opt/homebrew/bin/node', script: '/x/bin/agent.mjs', dir: '/tmp/zz-agent', home: '/tmp/zz-home', uid: 501 });
  const plan = { ...p, files: [] };
  const slept = [];
  let n = 0;
  applyServicePlan(plan, { print: () => {}, sleepFn: (ms) => slept.push(ms),
    spawnFn: (c, a) => (a[0] === 'bootstrap' && n++ < 1 ? { status: 5, stderr: 'Bootstrap failed: 5: Input/output error' } : { status: 0 }) });
  assert.equal(n, 2, 'bootstrap ran twice');
  assert.ok(slept.includes(3000) && slept.includes(1000), 'a second after bootout, 3 s before the retry');
  assert.throws(() => applyServicePlan(plan, { print: () => {}, sleepFn: () => {},
    spawnFn: (c, a) => (a[0] === 'bootstrap' ? { status: 5, stderr: 'Bootstrap failed: 5: Input/output error' } : { status: 0 }) }),
  /Bootstrap failed: 5[\s\S]*Wait 3 seconds and run install-service again/);
  assert.throws(() => applyServicePlan(plan, { print: () => {}, sleepFn: () => {},
    spawnFn: (c, a) => (a[0] === 'bootstrap' ? { status: 1, stderr: 'Load failed: 1' } : { status: 0 }) }), /Load failed/, 'other errors are not retried');
});

test('macOS: the service starts Homebrew\'s stable node link, not the Cellar path a brew upgrade deletes', () => {
  const real = (p) => ({ '/opt/homebrew/bin/node': '/opt/homebrew/Cellar/node/22.11.0/bin/node' }[p] ?? p);
  assert.equal(stableNode({ platform: 'darwin', execPath: '/opt/homebrew/Cellar/node/22.11.0/bin/node', real, exists: (p) => p === '/opt/homebrew/bin/node' }), '/opt/homebrew/bin/node');
  assert.equal(stableNode({ platform: 'darwin', execPath: '/Users/z/.nvm/versions/node/v22.1.0/bin/node', real, exists: () => true }), '/Users/z/.nvm/versions/node/v22.1.0/bin/node');
  assert.equal(stableNode({ platform: 'win32', execPath: WIN_NODE }), WIN_NODE);
});

test('status: is the agent running here, and when did it last ask the Hub', () => {
  const now = Date.parse('2026-11-22T12:00:00Z');
  assert.equal(localState(null).running, false);
  assert.match(localState({ pid: 42, seen_at: '2026-11-22T11:59:57Z' }, { now, alive: () => true }).text, /running in the background \(pid 42, asked the Hub 3 s ago\)/);
  assert.match(localState({ pid: 42, seen_at: '2026-11-22T11:50:00Z' }, { now, alive: () => true }).text, /not reached the Hub for 10 min/);
  assert.match(localState({ pid: 42, seen_at: '2026-11-22T11:00:00Z' }, { now, alive: () => false }).text, /not running \(it stopped 1 h ago\)/);
});

test('npm install: a failed install is tried once more from a clean folder with --legacy-peer-deps', async () => {
  const { npmInstall } = await import('../lib/remotion.mjs');
  const { writeFileSync, mkdirSync, existsSync } = await import('node:fs');
  const dir = mkdtempSync(join(tmpdir(), 'npmi-'));
  mkdirSync(join(dir, 'node_modules', 'x'), { recursive: true });
  writeFileSync(join(dir, 'package-lock.json'), '{}');
  const calls = [];
  const r = await npmInstall({ dir, packages: ['remotion@4.0.543'], platform: 'darwin', execPath: '/nowhere/bin/node',
    runFn: async (cmd, args) => { calls.push(args); return calls.length === 1 ? { code: 1, tail: 'ERESOLVE' } : { code: 0, tail: '' }; } });
  assert.equal(r.code, 0);
  assert.equal(calls.length, 2);
  assert.ok(!calls[0].includes('--legacy-peer-deps'));
  assert.ok(calls[1].includes('--legacy-peer-deps') && calls[1].includes('remotion@4.0.543'));
  assert.ok(!existsSync(join(dir, 'node_modules')) && !existsSync(join(dir, 'package-lock.json')), 'the half-made install is gone');
  const ok = []; await npmInstall({ dir, packages: ['a'], platform: 'darwin', execPath: '/nowhere/bin/node', runFn: async (c, a) => { ok.push(a); return { code: 0, tail: '' }; } });
  assert.equal(ok.length, 1, 'a good install runs once');
});
