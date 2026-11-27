import fs from 'fs';
import path from 'path';
import { Config } from '@remotion/cli/config';

// In the cloud (Linux) the kits use the Chrome that setup.sh links at
// /usr/bin/google-chrome; on a Mac or PC Remotion's own headless shell is used.
if (fs.existsSync('/usr/bin/google-chrome')) {
    Config.setBrowserExecutable('/usr/bin/google-chrome');
    Config.setChromiumOpenGlRenderer('swiftshader');
}

// '@motion' = pipeline/motion/src (found by walking up). The rig in
// kits/libraries/ imports react and remotion: they resolve to this folder's
// node_modules, so there is one copy of each.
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
