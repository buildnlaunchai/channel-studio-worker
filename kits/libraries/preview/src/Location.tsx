// Hub batch 1, phase 5: a channel's background (a location, tools/backgrounds.py) — its still preview (the
// Hub shows it before Approve) and a short reel (the camera drifts, the lights breathe, the fog moves, the cast
// stands and moves on the ground plane). Both draw with location-core.tsx, like the videos.
import React from 'react';
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from 'remotion';
import { LocationPlate, OnGround, driftCamera, groundAt, type Location, type LocationCamera, type LocationImg } from '../../location-core';
import { RigActor, planMoves, type ImgLike, type Move, type RigManifest } from '../../rig-core';

const INK = '#2F2C28';
const FONT = 'Helvetica, Arial, sans-serif';
const LImg: LocationImg = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;
const RImg: ImgLike = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;

export type CastIn = {
    manifest: RigManifest; base: string; parts?: Record<string, string>;
    /** 0 = the back of the floor band, 1 = the front */
    depth: number;
    /** its size against a standing person (a cat: about 0.45) */
    size?: number;
    moves?: Move[];
};
export type LocationProps = { location: Location; base: string; title?: string; cast?: CastIn[]; seconds?: number; camera?: { from?: number; to?: number; push?: number } };

const url = (base: string) => (f: string) => staticFile(`${base.replace(/\/+$/, '')}/${f}`);

/** The cast on the ground plane at a frame (each on its own depth, the nearest drawn last). */
const Cast: React.FC<{ loc: Location; cast: CastIn[]; frame: number; width: number; height: number; camera?: LocationCamera }> = ({ loc, cast, frame, width, height, camera }) => (
    <OnGround location={loc} camera={camera} width={width}>
        {[...cast].sort((a, b) => a.depth - b.depth).map((c, i) => {
            const g = groundAt(loc, c.depth, height);
            const h = g.person * (c.size ?? 1);
            const parts = { ...c.manifest.defaults, ...(c.parts || {}) };
            const moves = c.moves || [{ at: 0, do: 'place', x: 0.5 } as Move];
            const plan = planMoves(moves, { manifest: c.manifest, parts, fps: 30, stageWidth: width, height: h });
            return (
                <RigActor key={`${c.base}-${i}`} manifest={c.manifest} frame={frame} plan={plan} moves={moves} stageWidth={width} floorY={g.y} height={h}
                    parts={parts} uid={`loc-${i}`} assetUrl={url(c.base)} Img={RImg} seed={11 + i} fps={30} />
            );
        })}
    </OnGround>
);

export const LOCATION_STILL = { width: 1600, height: 1330 };

/** The still preview: the location at rest (the cast, or two stand-in marks where people stand), and three
 * camera moves below it (pan left, push in, pan right), so a person sees the parallax before Approve. */
export const LocationStill: React.FC<LocationProps> = ({ location: loc, base, title, cast = [] }) => {
    const frame = 24;
    const mainW = 1520, mainH = 855, smallW = 496, smallH = 279;
    const marks = cast.length ? null : [0.15, 0.85].map((d, i) => {
        const g = groundAt(loc, d, mainH);
        const w = g.person * 0.28;
        return (
            <div key={i} style={{ position: 'absolute', left: (i ? 0.66 : 0.4) * mainW - w / 2, top: g.y - g.person, width: w, height: g.person,
                borderRadius: `${w / 2}px ${w / 2}px 8px 8px`, background: 'rgba(255,255,255,0.28)', border: '3px dashed rgba(255,255,255,0.85)' }} />
        );
    });
    const shots: Array<[string, LocationCamera]> = [['pan left', { pan: -1 }], ['push in', { push: 1 }], ['pan right', { pan: 1 }]];
    return (
        <AbsoluteFill style={{ background: '#EFE9DD', padding: 40, fontFamily: FONT }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', color: INK }}>
                <div style={{ font: `700 36px ${FONT}` }}>{title || loc.name}</div>
                <div style={{ font: `500 20px ${FONT}`, color: '#6B675E' }}>Still preview · four layers: sky, middle, ground, foreground · not a video</div>
            </div>
            <div style={{ marginTop: 16, borderRadius: 12, overflow: 'hidden', width: mainW, height: mainH }}>
                <LocationPlate location={loc} assetUrl={url(base)} frame={frame} width={mainW} height={mainH} Img={LImg}>
                    {cast.length ? <Cast loc={loc} cast={cast} frame={frame} width={mainW} height={mainH} /> : marks}
                </LocationPlate>
            </div>
            <div style={{ display: 'flex', gap: 16, marginTop: 20 }}>
                {shots.map(([label, cam]) => (
                    <div key={label}>
                        <div style={{ borderRadius: 8, overflow: 'hidden', width: smallW, height: smallH }}>
                            <LocationPlate location={loc} assetUrl={url(base)} frame={frame} width={smallW} height={smallH} camera={cam} Img={LImg}>
                                {cast.length ? <Cast loc={loc} cast={cast} frame={frame} width={smallW} height={smallH} camera={cam} /> : null}
                            </LocationPlate>
                        </div>
                        <div style={{ font: `600 20px ${FONT}`, color: INK, marginTop: 6 }}>{label}</div>
                    </div>
                ))}
            </div>
        </AbsoluteFill>
    );
};

export const LOCATION_REEL = { width: 1920, height: 1080, fps: 30 };

/** A short reel: the camera drifts across the location, the lights breathe, the fog moves; the cast in it. */
export const LocationReel: React.FC<LocationProps> = ({ location: loc, base, cast = [], seconds = 8, camera = {} }) => {
    const frame = useCurrentFrame();
    const { width, height, fps } = LOCATION_REEL;
    const cam = driftCamera(frame, fps, seconds, camera.from ?? -0.7, camera.to ?? 0.7, camera.push ?? 0.25);
    return (
        <AbsoluteFill>
            <LocationPlate location={loc} assetUrl={url(base)} frame={frame} fps={fps} width={width} height={height} camera={cam} Img={LImg}>
                <Cast loc={loc} cast={cast} frame={frame} width={width} height={height} camera={cam} />
            </LocationPlate>
        </AbsoluteFill>
    );
};
export const locationReelFrames = (p: LocationProps): number => Math.round((p.seconds ?? 8) * LOCATION_REEL.fps);
