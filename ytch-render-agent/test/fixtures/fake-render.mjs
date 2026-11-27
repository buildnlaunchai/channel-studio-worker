// A stand-in for `remotion render` in the tests: prints "Rendered i/N" like
// Remotion does, can stay silent for a while, can crash, writes its pid.
//   node fake-render.mjs --frames 30 --every 20 --silent 0 --exit 0 --pidfile p
import { writeFileSync } from 'node:fs';

const arg = (k, d) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : d; };
const frames = Number(arg('frames', 30));
const every = Number(arg('every', 20));
const silent = Number(arg('silent', 0));
const exitCode = Number(arg('exit', 0));
const pidfile = arg('pidfile', null);
if (pidfile) writeFileSync(pidfile, String(process.pid));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

if (silent) await wait(silent);
for (let i = 0; i <= frames; i++) {
  process.stdout.write(`Rendered ${i}/${frames}, time remaining: 0s\r`);
  if (exitCode && i === Math.floor(frames / 2)) {
    process.stderr.write('Error: the browser crashed (fake)\n');
    process.exit(exitCode);
  }
  await wait(every);
}
process.stdout.write('\nEncoded 30/30\n');
