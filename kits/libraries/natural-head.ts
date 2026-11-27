// Writes tools/tests/fixtures/natural_head.json: the chest and head angles of rig-core's steady natural walk and
// run (naturalGaitCycle) for the weights and energies rig-core guesses and a few extremes, on Mira's rig (any rig
// with two legs gives the same angles). tools/rig_library.py natural_body_angles must give the same numbers (its
// test reads this file), and natural-head_test.ts checks that rig-core still does: after changing the natural gait
// in rig-core.tsx, run this, then update natural_body_angles until tools/tests/test_neck_natural.py passes.
//   deno run --no-check --allow-read --allow-write --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/natural-head.ts
import { gaitParams, naturalGaitCycle, rigOf, type GaitStyle, type RigManifest } from './rig-core.tsx';

export const STYLES: GaitStyle[] = [{}, { weight: 0.3, energy: 0.85 }, { weight: 0.85, energy: 0.2 }, { weight: 0.8, energy: 0.4 },
    { weight: 0.6, energy: 0.25 }, { weight: 1, energy: 1 }, { weight: 0, energy: 0 }];

export const naturalHeadTable = (m: RigManifest) => {
    const id = Object.keys(m.parts[m.types[0].id])[0];
    const { rig } = rigOf(m, { ...(m.defaults || {}), [m.types[0].id]: id });
    const view = Object.keys(rig.views).find((v) => rig.views[v].faces !== 'camera') || Object.keys(rig.views)[0];
    const rows: Array<{ kind: string; style: GaitStyle; frames: number; step: number; torso: number; head: number }> = [];
    for (const style of STYLES) {
        for (const kind of ['walk', 'run'] as const) {
            const n = Math.max(2, Math.round(gaitParams(kind, style).frames));
            for (let step = 0; step < n; step++) {
                const a = naturalGaitCycle(rig, view, kind, step, style)!.angles;
                rows.push({ kind, style, frames: n, step, torso: +(a.torso ?? 0).toFixed(4), head: +(a.head ?? 0).toFixed(4) });
            }
        }
    }
    return rows;
};

export const MIRA = new URL('./caparison-rigs/parts.json', import.meta.url);
export const TABLE = new URL('../../tools/tests/fixtures/natural_head.json', import.meta.url);

if (import.meta.main) {
    const m = JSON.parse(await Deno.readTextFile(MIRA)) as RigManifest;
    await Deno.writeTextFile(TABLE, JSON.stringify(naturalHeadTable(m), null, 0).replace(/\},\{/g, '},\n{') + '\n');
    console.log(`wrote ${TABLE.pathname}`);
}
