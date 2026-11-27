// Hub batch 5, phase 5: expressions that read (rig-core EXPRESSION_RULES). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/expressions_test.ts
// (tools/tests/test_expressions.py runs it when deno is installed.)
// From Debtland: on Maya, "angry" drew a toothy smile (her rig stored angry → grin), and "worried" and "tired" looked
// the same. For EVERY rig character, whatever its rig stored (Rico and Desmond here were built with angry → grin):
// angry = lowered, pinched brows + angry eyes + a frown or tight closed mouth, never a smile, a grin or teeth;
// worried = raised inner brows + wider eyes + a small tense mouth; tired = half-closed lids + flat brows + relaxed.
import { assert, assertEquals, assertNotEquals } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import { EXPRESSION_RULES, SMILE_MOUTHS, expressionStates, rigFrameState, rigPose, type CutoutRig, type RigManifest } from './rig-core.tsx';
import mira from './caparison-rigs/parts.json' with { type: 'json' };
import gus from './testdata/gus.parts.json' with { type: 'json' };
import rico from './testdata/rico.parts.json' with { type: 'json' };
import desmond from './testdata/desmond.parts.json' with { type: 'json' };

const M = (x: unknown) => x as unknown as RigManifest;
const PEOPLE: Record<string, RigManifest> = { mira: M(mira), gus: M(gus), rico: M(rico), desmond: M(desmond) };
const rigOfM = (m: RigManifest): CutoutRig => (Object.values(m.parts[m.types[0].id])[0] as { rig: CutoutRig }).rig;
const partsOf = (m: RigManifest) => ({ [m.types[0].id]: Object.keys(m.parts[m.types[0].id])[0] });
const has = (r: CutoutRig, e: string) => !!(r.face && r.face.expressions[e]);
const stateAt = (m: RigManifest, e: string, view?: string) => rigFrameState(m, { parts: partsOf(m), frame: 5, expression: e, blink: false, sway: 0, view });

Deno.test('the rigs Maya was built like still say angry → grin: the bug is in the data, the rule fixes it at draw time', () => {
    assertEquals(rigOfM(PEOPLE.rico).face!.expressions.angry.mouth, 'grin');
    assertEquals(rigOfM(PEOPLE.desmond).face!.expressions.angry.mouth, 'grin');
});

Deno.test('angry never draws a smile, a grin or teeth — every character, front and 3/4', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        if (!has(r, 'angry')) continue;
        for (const view of Object.keys(r.views)) {
            const st = stateAt(m, 'angry', view).states;
            assert(!SMILE_MOUTHS.includes(st.mouth), `${name} ${view}: angry draws mouth "${st.mouth}"`);
            assert(['tight', 'frown', 'mbp', 'a', 'rest', 'x'].includes(st.mouth), `${name} ${view}: angry's mouth ${st.mouth} is closed`);
            assertEquals(st.brow, 'angry', `${name}: angry brows`);
            if (r.slots.eye.states.includes('angry')) assertEquals(st.eye, 'angry', `${name}: angry eyes`);
        }
    }
});

Deno.test('worried and tired never look the same: eyes, brows and mouth all differ', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        if (!has(r, 'worried') || !has(r, 'tired')) continue;
        const w = expressionStates(r, 'worried'), t = expressionStates(r, 'tired');
        for (const slot of ['eye', 'brow', 'mouth']) assertNotEquals(w[slot], t[slot], `${name}: worried and tired share their ${slot} (${w[slot]})`);
        assert(['wide', 'open', 'neutral'].includes(w.eye) && w.brow === 'worried', `${name}: worried = wider eyes, raised inner brows (${JSON.stringify(w)})`);
        assert(['half', 'narrow'].includes(t.eye) && t.brow === 'neutral' && ['x', 'rest'].includes(t.mouth), `${name}: tired = half lids, flat brows, relaxed (${JSON.stringify(t)})`);
    }
});

Deno.test('Mira (hand-made) follows the same rules: her tired has flat brows, not worried ones', () => {
    const r = rigOfM(PEOPLE.mira);
    assertEquals(r.face!.expressions.tired.brow, 'worried');           // as she was drawn
    const t = expressionStates(r, 'tired');
    assertEquals([t.eye, t.brow, t.mouth], ['half', 'neutral', 'rest']);
});

Deno.test('angry lowers and pinches the brows (facing us); worried lifts them; tired lowers them; the eyes stay put', () => {
    for (const [name, m] of Object.entries(PEOPLE)) {
        const r = rigOfM(m);
        const front = Object.keys(r.views).find((v) => r.views[v].faces === 'camera')!;
        const at = (e: string) => {
            const st = stateAt(m, e, front);
            const pl = rigPose(r, front, { angles: st.angles, states: st.states, grow: st.grow, nudge: st.nudge });
            return { br: [pl.brow_r.frame[4], pl.brow_r.frame[5]], bl: [pl.brow_l.frame[4], pl.brow_l.frame[5]], er: [pl.eye_r.frame[4], pl.eye_r.frame[5]] };
        };
        const n = at('neutral');
        for (const e of ['angry', 'worried', 'tired'].filter((x) => has(r, x))) {
            const s = at(e);
            const gap = (p: typeof n) => Math.abs(p.bl[0] - p.br[0]);
            const dy = s.br[1] - n.br[1];
            assertEquals(s.er, n.er, `${name} ${e}: the eyes do not move`);
            if (e === 'angry') { assert(dy > 0 && gap(s) < gap(n), `${name} angry: brows down (${dy.toFixed(1)}) and together (${gap(s).toFixed(1)} < ${gap(n).toFixed(1)})`); }
            if (e === 'worried') assert(dy < 0, `${name} worried: brows up (${dy.toFixed(1)})`);
            if (e === 'tired') assert(dy > 0 && Math.abs(gap(s) - gap(n)) < 1e-6, `${name} tired: brows flat and low (${dy.toFixed(1)})`);
        }
    }
});

Deno.test('the rules exist for the three expressions and never allow a smile', () => {
    for (const e of ['angry', 'worried', 'tired']) {
        const r = EXPRESSION_RULES[e];
        assert(r && r.mouth.every((mo) => !SMILE_MOUTHS.includes(mo)), e);
    }
});
