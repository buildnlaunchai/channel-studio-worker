import { bundle } from '@remotion/bundler';
import { renderStill, selectComposition, openBrowser } from '@remotion/renderer';
import fs from 'fs';
const frames = process.argv[2].split(',').map(Number);
const outDir = process.argv[3] || 'out/st';
fs.mkdirSync(outDir, { recursive: true });
const serveUrl = fs.existsSync('build/index.html') && process.env.REBUNDLE !== '1' ? 'build' : await bundle({ entryPoint: 'src/index.ts', publicDir: 'public' });
const browser = await openBrowser('chrome', { browserExecutable: '/usr/bin/google-chrome', chromiumOptions: { gl: 'swiftshader' } });
const comp = await selectComposition({ serveUrl, id: 'Main', puppeteerInstance: browser });
for (const fr of frames) {
  await renderStill({ composition: comp, serveUrl, frame: fr, output: `${outDir}/f${String(fr).padStart(5, '0')}.jpg`, imageFormat: 'jpeg', jpegQuality: 80, puppeteerInstance: browser, scale: 0.5 });
}
await browser.close({ silent: true });
console.log('done', frames.length);
