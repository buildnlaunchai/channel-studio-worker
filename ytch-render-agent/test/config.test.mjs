// Where the token lives, its file mode, redaction, and the background service files.
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { configDir, readToken, workerUrl, writeConfig, writeToken } from '../lib/config.mjs';
import { servicePlan } from '../lib/service.mjs';
import { redact } from '../lib/util.mjs';
import { TOKEN } from './helpers.mjs';

test('config folder per platform', () => {
  assert.equal(configDir({ platform: 'darwin', env: {}, home: '/Users/z' }), '/Users/z/.channel-studio-render-agent');
  assert.equal(configDir({ platform: 'linux', env: {}, home: '/home/z' }), '/home/z/.channel-studio-render-agent');
  assert.equal(configDir({ platform: 'win32', env: { APPDATA: 'C:\\Users\\z\\AppData\\Roaming' }, home: 'C:\\Users\\z' }),
    'C:\\Users\\z\\AppData\\Roaming\\channel-studio-render-agent');
  assert.equal(configDir({ platform: 'win32', env: {}, home: 'C:\\Users\\z' }), 'C:\\Users\\z\\AppData\\Roaming\\channel-studio-render-agent', 'no APPDATA: the roaming folder');
  assert.equal(configDir({ platform: 'darwin', env: { YTCH_AGENT_HOME: '/tmp/a' } }), '/tmp/a');
});

test('the token file is owner-only (0600) and only takes an agent token', () => {
  const dir = mkdtempSync(join(tmpdir(), 'cfg-'));
  const file = writeToken(dir, `  ${TOKEN}\n`);
  if (process.platform !== 'win32') assert.equal(statSync(file).mode & 0o777, 0o600);
  assert.equal(readToken(dir, {}), TOKEN);
  assert.equal(readToken(dir, { YTCH_AGENT_TOKEN: 'ytra_env' }), 'ytra_env');
  assert.throws(() => writeToken(dir, 'hunter2'), /not an agent token/);
  assert.throws(() => writeToken(dir, 'ytra_short'), /not an agent token/);
});

test('the worker URL: flag, then env, then config.json', () => {
  const dir = mkdtempSync(join(tmpdir(), 'cfg-'));
  assert.equal(workerUrl(dir, { env: {} }), null);
  writeConfig(dir, { url: 'https://x.supabase.co/functions/v1/ytch-worker' });
  assert.equal(workerUrl(dir, { env: {} }), 'https://x.supabase.co/functions/v1/ytch-worker');
  assert.equal(workerUrl(dir, { env: { YTCH_WORKER_URL: 'https://env/' } }), 'https://env/');
  assert.equal(workerUrl(dir, { flag: 'https://flag/', env: { YTCH_WORKER_URL: 'https://env/' } }), 'https://flag/');
  assert.throws(() => workerUrl(dir, { flag: 'ftp://x' }), /https/);
});

test('redaction: the token and anything shaped like one', () => {
  assert.equal(redact(`Bearer ${TOKEN} failed`, TOKEN), 'Bearer [redacted] failed');
  assert.equal(redact(`other ytra_${'f'.repeat(64)} here`), 'other [redacted] here');
});

test('macOS LaunchAgent: keeps running, logs to the agent folder, no token in it', () => {
  const p = servicePlan({ action: 'install', platform: 'darwin', node: '/opt/homebrew/bin/node', script: '/x/bin/agent.mjs', dir: '/Users/z/.channel-studio-render-agent', home: '/Users/z', uid: 501 });
  const f = p.files[0];
  assert.equal(f.path, '/Users/z/Library/LaunchAgents/com.buildnlaunchai.channel-studio-render-agent.plist');
  for (const s of ['<key>RunAtLoad</key><true/>', '<key>KeepAlive</key><true/>', '/Users/z/.channel-studio-render-agent/logs/agent.log', '<string>start</string>']) assert.ok(f.content.includes(s), s);
  assert.ok(!/ytra_/.test(f.content));
  assert.deepEqual(p.commands[1], ['launchctl', 'bootstrap', 'gui/501', f.path]);
});

test('package.json: no dependencies', () => {
  const pkg = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8'));
  assert.equal(pkg.dependencies, undefined);
  assert.equal(pkg.bin['ytch-render-agent'], 'bin/agent.mjs');
});
