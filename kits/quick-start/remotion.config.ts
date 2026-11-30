import fs from 'fs';
import path from 'path';
import { Config } from '@remotion/cli/config';

Config.setBrowserExecutable('/usr/bin/google-chrome');
Config.setChromiumOpenGlRenderer('swiftshader');

// '@motion' = pipeline/motion/src, the shared motion library. Found by walking
// up from the project, so it also works in a copy of the kit under
// work/<episode>/. Its imports of react and remotion resolve to this kit's
// node_modules (one copy of each).
const findUp = (dir: string): string => {
    const p = path.join(dir, 'pipeline', 'motion', 'src');
    if (fs.existsSync(p)) return p;
    const up = path.dirname(dir);
    if (up === dir) throw new Error('pipeline/motion/src not found above ' + process.cwd());
    return findUp(up);
};
const motion = findUp(process.cwd());
Config.overrideWebpackConfig((c) => ({
    ...c,
    resolve: {
        ...c.resolve,
        alias: { ...(c.resolve?.alias as Record<string, string>), '@motion': motion },
        modules: [...(c.resolve?.modules ?? ['node_modules']), path.join(process.cwd(), 'node_modules')],
    },
}));
