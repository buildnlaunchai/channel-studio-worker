// <DepthLocation>: one of the channel's BACKGROUNDS (Studio › Backgrounds, or a flat picture split by
// tools/depth_planes.py) on the Look: 2.5D Depth stage (pipeline/motion depth.tsx). Each plate goes on its plane
// (location.json → planes; default sky → far, mid → distant, ground → floor, fore → foreground), the measured lights
// glow and breathe on the distant plane, the people (children) stand on the subject plane between the floor and the
// foreground prop, and `locationStage(loc)` gives the stage its floor and haze.
//
//   import { DepthLocation, locationStage, groundFeet } from '<repo>/kits/libraries/DepthLocation';
//   const loc = locations.locations.find((l) => l.key === 'pizzeria_street')!;
//   const st = locationStage(loc.location);
//   <DepthStage depth={scene.depth} floor={st.floor} haze={st.haze}>
//     <DepthLocation location={loc.location} base={loc.base}>
//       <LitFigure box={…} lights={useLocationLights(loc.location, 0.6)}><LibraryRig … /></LitFigure>
//     </DepthLocation>
//   </DepthStage>
//
// OFF (the channel's switch): the location is drawn by location-core exactly as <LocationScene> draws it today.
import React from 'react';
import { Img, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { DepthFloor, DepthPlane, useDepthLook, type Floor, type PlaneName } from '@motion';
import { LocationPlate, OnGround, isPainted, lightLevel, type Location, type LocationImg } from './location-core';

/** The plane of each layer id (tools/depth_planes.py LAYER_PLANE). */
export const LAYER_PLANE: Record<string, PlaneName | 'floor'> = { sky: 'far', mid: 'distant', middle: 'middle', ground: 'floor', fore: 'foreground' };

/** The stage's floor and haze for a location: the horizon and the subject's feet row (tools/depth_planes.py floor_of). */
export const locationStage = (loc: Location): { floor: Floor; haze: string } => {
    const hz = loc.horizon ?? 0.55;
    const back = loc.floor?.back ?? hz + 0.06, front = loc.floor?.front ?? 0.96;
    return { floor: { horizon: hz, feet: +(back + 0.65 * (front - back)).toFixed(4) }, haze: loc.fog?.color ?? '#30364a' };
};

/** Where a person stands so their feet are on the floor row that moves with the subject (frame px). */
export const groundFeet = (loc: Location, height: number) => locationStage(loc).floor.feet * height;

const RImg: LocationImg = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;

const hexA = (hex: string, a: number) => {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
    const n = m ? parseInt(m[1], 16) : 0x202040;
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${Math.max(0, Math.min(1, a)).toFixed(3)})`;
};

export const DepthLocation: React.FC<{ location: Location & { planes?: Record<string, string> }; base: string; children?: React.ReactNode }> = ({ location: loc, base, children }) => {
    const on = useDepthLook();
    const frame = useCurrentFrame();
    const { fps, width, height } = useVideoConfig();
    const url = (f: string) => staticFile(`${base.replace(/\/+$/, '')}/${f}`);
    if (!on) {
        return (
            <DepthPlane plane="subject">
                <LocationPlate location={loc} assetUrl={url} frame={frame} fps={fps} width={width} height={height} Img={RImg}>
                    <OnGround location={loc} width={width}>{children}</OnGround>
                </LocationPlate>
            </DepthPlane>
        );
    }
    // A painted place (one picture split into plates): ONE picture on one plane, no fog band, never pulled apart.
    if (isPainted(loc)) {
        return (
            <>
                <DepthPlane plane="distant" atmosphere={false}>
                    {loc.layers.map((l) => <Img key={l.id} src={url(l.file)} alt="" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' }} />)}
                </DepthPlane>
                <DepthPlane plane="subject">{children}</DepthPlane>
            </>
        );
    }
    const planeOf = (id: string) => (loc.planes?.[id] as PlaneName | 'floor' | undefined) ?? LAYER_PLANE[id];
    const img = (file: string) => <Img src={url(file)} alt="" style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover' }} />;
    const layers = loc.layers.map((l) => ({ ...l, plane: planeOf(l.id) }));
    const at = (p: string) => layers.filter((l) => l.plane === p);
    const glows = loc.lights.map((L, i) => {
        const size = L.r * 2 * width;
        return <div key={`g${i}`} style={{ position: 'absolute', left: L.x * width - size / 2, top: L.y * height - size / 2, width: size, height: size, borderRadius: '50%',
            background: `radial-gradient(circle, ${hexA(L.color, 0.5)} 0%, ${hexA(L.color, 0.18)} 40%, ${hexA(L.color, 0)} 70%)`, opacity: lightLevel(i, frame, fps), mixBlendMode: 'screen' }} />;
    });
    const fogA = Math.min(0.8, loc.fog.amount) * (0.88 + 0.12 * Math.sin((2 * Math.PI * frame) / fps / 9));
    return (
        <>
            {at('far').map((l) => <DepthPlane key={l.id} plane="far">{img(l.file)}</DepthPlane>)}
            {at('distant').map((l) => <DepthPlane key={l.id} plane="distant">{img(l.file)}{glows}</DepthPlane>)}
            <DepthPlane plane="distant" atmosphere={false}>
                <div style={{ position: 'absolute', left: 0, right: 0, top: (loc.horizon - 0.2) * height, height: 0.3 * height,
                    background: `linear-gradient(to bottom, ${hexA(loc.fog.color, 0)} 0%, ${hexA(loc.fog.color, fogA)} 66%, ${hexA(loc.fog.color, 0)} 100%)` }} />
            </DepthPlane>
            {at('middle').map((l) => <DepthPlane key={l.id} plane="middle">{img(l.file)}</DepthPlane>)}
            {at('floor').map((l) => <DepthFloor key={l.id}>{img(l.file)}</DepthFloor>)}
            <DepthPlane plane="subject">{children}</DepthPlane>
            {at('foreground').map((l) => <DepthPlane key={l.id} plane="foreground">{img(l.file)}</DepthPlane>)}
        </>
    );
};
