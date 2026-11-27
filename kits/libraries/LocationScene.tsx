// <LocationScene>: one of the channel's BACKGROUNDS (Studio › Backgrounds, hub batch 1) as the plates of a
// Remotion scene: the four layers with parallax, fog that drifts, lights that breathe (never a flicker), and
// the scene's people on the ground plane. The drawing is location-core's (shared with the Hub's preview).
//
//   import { LocationScene, OnGround, groundAt } from '<repo>/kits/libraries/LocationScene';
//   import locations from './locations.json';                 // tools/backgrounds.py fetch … --public public
//   const loc = locations.locations.find((l) => l.key === 'pizzeria_street')!;
//   <LocationScene location={loc.location} base={loc.base} camera={{ pan: -0.4 + 0.8 * progress }}>
//       <LibraryActor … floorY={groundAt(loc.location, 0.3, height).y} height={groundAt(loc.location, 0.3, height).person} />
//   </LocationScene>
//
// `children` are drawn between the ground and the foreground prop and move with the ground plane (camera
// pan and push), so a character stands on the floor in every frame.
import React from 'react';
import { Img, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { LocationPlate, OnGround, type Location, type LocationCamera, type LocationImg } from './location-core';

export { OnGround, groundAt, placeOnGround, driftCamera, type Location, type LocationCamera } from './location-core';

const RImg: LocationImg = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;

export const LocationScene: React.FC<{
    location: Location;
    /** the location's folder under public/ (locations.json → base, e.g. "locations/pizzeria_street") */
    base: string;
    camera?: LocationCamera;
    fog?: number;
    lights?: boolean;
    children?: React.ReactNode;
}> = ({ location, base, camera, fog, lights, children }) => {
    const frame = useCurrentFrame();
    const { fps, width, height } = useVideoConfig();
    const url = (f: string) => staticFile(`${base.replace(/\/+$/, '')}/${f}`);
    return (
        <LocationPlate location={location} assetUrl={url} frame={frame} fps={fps} width={width} height={height} camera={camera}
            fog={fog} lights={lights} Img={RImg}>
            <OnGround location={location} camera={camera} width={width}>{children}</OnGround>
        </LocationPlate>
    );
};
