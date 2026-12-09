import test from 'node:test';
import assert from 'node:assert/strict';
import { deviceName, detect, VERSION } from '../lib/system.mjs';

test('1.5.0: the computer tells the Hub its own name', () => {
  const n = deviceName('linux');
  assert.ok(n && n.length <= 60 && !/[\u0000-\u001f]/.test(n));
  assert.equal(detect({ platform: 'linux' }).device_name, n);
  assert.equal(VERSION, '1.5.1');
});
