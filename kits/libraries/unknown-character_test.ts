// Hub batch 6, phase 3: an unknown character never crashes a draw (rig-core hasCharacter, MissingFigure). Run:
//   deno test --no-check --allow-read --allow-env=NODE_ENV --config kits/libraries/deno.test.json kits/libraries/unknown-character_test.ts
// (tools/tests/test_unknown_character.py runs it when deno is installed.)
// Side Hustle Math: Dave pointed into Jake's library (built-jake-9c5fe6) and the draw threw 'unknown character "dave"'.
import { assert, assertEquals, assertThrows } from 'https://deno.land/std@0.224.0/assert/mod.ts';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { MissingFigure, RigError, hasCharacter, missingCharacterText, rigFrameState, type RigManifest } from './rig-core.tsx';
import rico from './testdata/rico.parts.json' with { type: 'json' };
import mira from './caparison-rigs/parts.json' with { type: 'json' };

const RICO = rico as unknown as RigManifest;

Deno.test('hasCharacter: the library holds the character the parts name, or not', () => {
    assert(hasCharacter(RICO, { character: 'rico', view: 'three-quarter' }));
    assert(!hasCharacter(RICO, { character: 'dave', view: 'three-quarter' }), "Dave is not in Rico's build");
    assert(hasCharacter(mira as unknown as RigManifest, { character: 'mira-hale' }));
    assert(!hasCharacter(null, { character: 'rico' }));
    assert(!hasCharacter(RICO, null));
    assert(!hasCharacter(RICO, {}));
});

Deno.test("the old way: drawing Dave from another character's library throws deep inside the draw (what took the page down)", () => {
    assertThrows(() => rigFrameState(RICO, { parts: { character: 'dave' }, frame: 0 }), RigError, 'unknown character "dave"');
});

Deno.test('the words a person reads', () => {
    assertEquals(missingCharacterText('dave'), 'Dave has no character yet: build one in Characters');
    assertEquals(missingCharacterText('Dave'), 'Dave has no character yet: build one in Characters');
    assertEquals(missingCharacterText('nonna-vee'), 'Nonna vee has no character yet: build one in Characters');
    assertEquals(missingCharacterText(''), 'This person has no character yet: build one in Characters');
});

Deno.test('MissingFigure: a plain stand-in with the words (never a guess at a look)', () => {
    const svg = renderToStaticMarkup(React.createElement(MissingFigure, { height: 200, name: 'dave' }));
    assert(svg.startsWith('<svg'), svg);
    assert(svg.includes('Dave has no character yet: build one in Characters'));
    assert(svg.includes('height="200"'));
    assert(!svg.includes('<image'), 'no picture of anyone');
});
