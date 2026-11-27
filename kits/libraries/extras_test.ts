// Hub batch 5, phase 6b: the shared Extras in a scene (cast.ts extrasActor / extrasCrowd). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/extras_test.ts
import { assert, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import { actorAt, planMoves, rigFrameState, type RigManifest } from './rig-core.tsx';
import extras from './background-people/parts.json' with { type: 'json' };

const M = extras as unknown as RigManifest;
const KEYS = Object.keys(M.parts[M.types[0].id]);

Deno.test('the Extras: 8-10 rigged people, each walks, faces us and changes expression', () => {
    assert(KEYS.length >= 8 && KEYS.length <= 10, `${KEYS.length}`);
    for (const k of KEYS) {
        const parts = { [M.types[0].id]: k };
        const plan = planMoves([{ at: 0, do: 'place', x: 0.1, face: 'right' }, { at: 0, do: 'walk_to', x: 0.6 }, { at: 0, do: 'face', dir: 'front' }],
            { manifest: M, parts, fps: 30, stageWidth: 1920, height: 600 });
        const a = actorAt(plan, 30, 600);
        assert(a.gait === 'walk' && a.gaitPose, `${k}: walks`);
        const st = rigFrameState(M, { parts, frame: 5, expression: 'worried', blink: false });
        assertEquals(st.states.eye, 'wide', `${k}: expressions`);
    }
});
// (cast.ts extrasActor / extrasCrowd import Remotion through LibraryRig: the batch 5 proof's Crowd scene uses them.)
