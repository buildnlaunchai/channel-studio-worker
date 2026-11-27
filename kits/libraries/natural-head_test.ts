// rig-core's natural walk and run still turn the chest and head as tools/tests/fixtures/natural_head.json says (the
// numbers tools/rig_library.py natural_body_angles gives, so the worker's drawn-neck check poses what is drawn).
// After changing the natural gait in rig-core.tsx: run natural-head.ts, update natural_body_angles, run both tests.
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/natural-head_test.ts
import { assert, assertAlmostEquals, assertEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import { MIRA, TABLE, naturalHeadTable } from './natural-head.ts';
import type { RigManifest } from './rig-core.tsx';

Deno.test('rig-core natural walk and run: chest and head angles as natural_head.json (the worker neck check poses these)', async () => {
    const m = JSON.parse(await Deno.readTextFile(MIRA)) as RigManifest;
    const want = JSON.parse(await Deno.readTextFile(TABLE)) as ReturnType<typeof naturalHeadTable>;
    const got = naturalHeadTable(m);
    assertEquals(got.length, want.length);
    got.forEach((g, i) => {
        const w = want[i];
        assertEquals([g.kind, g.frames, g.step, JSON.stringify(g.style)], [w.kind, w.frames, w.step, JSON.stringify(w.style)]);
        assertAlmostEquals(g.head, w.head, 1e-3);
        assertAlmostEquals(g.torso, w.torso, 1e-3);
    });
    // the drawn run never turns the head 7 degrees against the chest for a guessed style (the stored run's -7 to -8)
    assert(got.filter((r) => r.kind === 'run' && JSON.stringify(r.style) !== '{"weight":1,"energy":1}').every((r) => r.head > -6.5));
});
