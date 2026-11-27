// Previews of the character libraries (kits/libraries/).
//
// LibrariesPreview (8 s, 1920 x 1080): one character from EACH installed
// library side by side (the list comes from libraries.generated.ts, so a new
// library shows up here after `python3 tools/rig_library.py build`), each
// living: blinking and talking where the library has faces, swaying, and
// changing pose once inside its outfit; every library's credit line under it.
//
// CastPreview (6 s, 1080 x 1920): two DIT cast members from the Hub seed
// (seeds/dit.json, the same values the Hub's v26 seed writes) talking in turn.
import React from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { LibraryRig, getLibrary, libraryIds, outfitMates, rootType, speechFromWords, type PoseKey, type RigManifest } from '../../LibraryRig';
import { castMember, type Cast } from '../../cast';
import seed from '../../seeds/dit.json';

export const LIBRARIES_FRAMES = 240;
export const CAST_FRAMES = 180;
const INK = '#3B3A36';
const FONT = 'Helvetica, Arial, sans-serif';

// "We have a situation in sector seven. Nobody touches the door." (seconds, as TTS word times)
const WORDS = [
    [0.3, 0.45], [0.5, 0.7], [0.72, 0.8], [0.82, 1.35], [1.38, 1.5], [1.52, 1.9], [1.93, 2.3],
    [2.6, 2.95], [2.98, 3.3], [3.32, 3.42], [3.45, 3.75],
].map(([start, end]) => ({ start, end }));

/** The library's showcase character: the DIT seed's first member for its library, else the library defaults. */
const showcase = (m: RigManifest, i: number) => {
    const cast = seed as unknown as Cast;
    const own = cast.characters.find((c) => c.library === m.library);
    const parts = own ? { ...own.parts } : { ...m.defaults };
    // one pose change inside the outfit: the first poseable type with an outfit mate
    let timeline: PoseKey[] | undefined;
    for (const t of m.types.filter((x) => x.poseable)) {
        const mates = (own?.poses?.[t.id] || outfitMates(m, t.id, parts[t.id])).filter((p) => p !== parts[t.id]);
        if (mates.length) { timeline = [{ from: 120, parts: { [t.id]: mates[0] } }]; break; }
    }
    return { parts, timeline, tint: own?.tint || undefined, seed: own?.seed ?? 31 + i * 17, name: own?.name };
};

export const LibrariesPreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps, width } = useVideoConfig();
    const ids = libraryIds();
    const colW = width / ids.length;
    const FLOOR = 860;
    const H = 640;
    return (
        <AbsoluteFill style={{ background: '#EFE9DD' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#E2DACB' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR - 3, height: 6, background: INK }} />
            <div style={{ position: 'absolute', top: 46, width: '100%', textAlign: 'center', font: `700 38px ${FONT}`, letterSpacing: 6, color: INK }}>
                CHARACTER LIBRARIES · {ids.length} INSTALLED
            </div>
            {ids.map((id, i) => {
                const m = getLibrary(id);
                const s = showcase(m, i);
                const fam = m.families[m.parts[rootType(m).id][s.parts[rootType(m).id]].family || ''];
                const [, , vw, vh] = fam.view;
                const w = (H * vw) / vh;
                // the feet on the floor: the family's ground line, in view units, scaled
                const top = FLOOR - ((fam.ground - fam.view[1]) / vh) * H;
                const left = colW * i + (colW - w) / 2;
                const talks = !!m.face || !!(m.roles && m.roles.talk) || m.kind === 'rig';
                const speech = talks ? speechFromWords(WORDS, fps, i * 30) : undefined;
                return (
                    <React.Fragment key={id}>
                        <LibraryRig library={id} parts={s.parts} timeline={s.timeline} tint={s.tint} seed={s.seed} speech={speech}
                            poseChange={i % 2 ? 'fade' : 'squash'} flip={i % 2 === 1} height={H} style={{ position: 'absolute', left, top }} />
                        <div style={{ position: 'absolute', left: colW * i, width: colW, top: FLOOR + 34, textAlign: 'center' }}>
                            <div style={{ font: `700 34px ${FONT}`, letterSpacing: 3, color: INK, textTransform: 'uppercase' }}>{m.name}</div>
                            <div style={{ font: `400 22px ${FONT}`, color: INK, marginTop: 8 }}>
                                {s.name ? `${s.name} · ` : ''}{m.kind === 'rig' ? 'cut-out rig: blinks, talks, breathes; real walk' : m.kind === 'frames' ? 'talk pose, breathes; real walk and run cycles'
                                    : talks ? 'blinks, talks, sways' : 'sways (faceless art: no blink or talk)'}
                            </div>
                            <div style={{ font: `400 20px ${FONT}`, color: '#6B675E', marginTop: 10 }}>{m.credit}</div>
                        </div>
                    </React.Fragment>
                );
            })}
            <div style={{ position: 'absolute', right: 24, bottom: 16, font: `400 18px ${FONT}`, color: '#8A857A' }}>frame {frame}</div>
        </AbsoluteFill>
    );
};

export const CastPreview: React.FC = () => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const cast = seed as unknown as Cast;
    const H = 930;
    // two members of a parts library (their poses change); a rig member shows in RigPreview
    const posed = cast.characters.filter((c) => getLibrary(c.library).kind !== 'rig' && getLibrary(c.library).kind !== 'frames');
    const a = posed[0];
    const b = posed[1];
    const m = getLibrary(a.library);
    const fam = m.families[m.parts[rootType(m).id][a.parts[rootType(m).id]].family || ''];
    const W = (H * fam.view[2]) / fam.view[3];
    const FLOOR = 1520;
    const top = FLOOR - ((fam.ground - fam.view[1]) / fam.view[3]) * H;
    const aPoses = a.poses?.pose || [];
    const bPoses = b.poses?.pose || [];
    return (
        <AbsoluteFill style={{ background: '#EFE9DD' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR, bottom: 0, background: '#E2DACB' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: FLOOR - 3, height: 6, background: INK }} />
            <div style={{ position: 'absolute', top: 120, width: '100%', textAlign: 'center', font: `700 40px ${FONT}`, letterSpacing: 6, color: INK }}>DIT CAST · FROM THE HUB SEED</div>
            <LibraryRig {...castMember(cast, a.key, [{ from: 72, parts: { pose: aPoses[1] || aPoses[0] } }])} speech={speechFromWords(WORDS, fps)}
                poseChange="squash" height={H} style={{ position: 'absolute', left: 30, top }} />
            <LibraryRig {...castMember(cast, b.key, [{ from: 110, parts: { pose: bPoses[1] || bPoses[0] } }])} talking={frame >= 118 && frame < 172}
                flip height={H} style={{ position: 'absolute', left: 1080 - 30 - W, top }} />
            {[[30, a.name], [1080 - 30 - W, b.name]].map(([x, n]) => (
                <div key={String(n)} style={{ position: 'absolute', left: Number(x), width: W, top: FLOOR + 70, textAlign: 'center', font: `700 34px ${FONT}`, letterSpacing: 3, color: INK, textTransform: 'uppercase' }}>{n}</div>
            ))}
            <div style={{ position: 'absolute', bottom: 60, width: '100%', textAlign: 'center', font: `400 24px ${FONT}`, color: '#6B675E' }}>{m.credit}</div>
        </AbsoluteFill>
    );
};
