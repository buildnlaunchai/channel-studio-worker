// <LibraryRig library="…">: a character from any installed character
// library (kits/libraries/<id>/), in a Remotion composition. The drawing is
// rig-core's (shared with the Hub's Character Builder); the libraries come
// from libraries.generated.ts (tools/rig_library.py build), so no library
// is named here and a new one works without code changes.
//
// <LibraryActor>: the same character moving on a stage (enter, exit,
// walk_to, run_to, face, actions; rig-core's planMoves). A frames library's
// pictures are the bundled files, drawn with Remotion's <Img>, which waits
// for each picture before the frame is rendered.
//
// <FigureRig spec={…}> / <FigureActor>: a Guide cast member with no
// Character, drawn in code from its Look (look-figure.ts; the spec comes
// from characters.json → figures). The same rig-core draws it, so it
// blinks, talks, sways, changes pose and moves like a library character.
import React, { useId } from 'react';
import { Img, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { LIBRARIES, LIBRARY_FILES } from './libraries.generated';
import { RigActor, RigError, RigFigure, type AssetUrl, type ImgLike, type RigActorProps, type RigFigureProps, type RigManifest } from './rig-core';
import { figureManifest, type FigureSpec } from './look-figure';

export * from './rig-core';
export { FIGURE_POSES, FIGURE_VIEW, FigureError, figureHead, figureManifest, figureParts, figurePoses, type FigureSpec } from './look-figure';

export type LibraryRigProps = Omit<RigFigureProps, 'manifest' | 'frame' | 'uid'> & {
    /** A library id (a folder under kits/libraries/ with a library.json). */
    library: string;
};

export type LibraryActorProps = Omit<RigActorProps, 'manifest' | 'frame' | 'uid' | 'fps'> & { library: string };

// contract 28: characters made in the Hub (Upload rig, Freestyle, OpenAI) are one-character rig libraries
// ("built-<key>-<tag>") that are not in the registry: tools/characters.py fetch --public <kit>/public downloads
// each into public/built/<id>/ and writes its manifest into characters.json → built. registerCast(cast) (castMember
// and castActor call it) makes them drawable like any installed library.
const BUILT: Record<string, { manifest: RigManifest; base: string }> = {};
export const registerBuilt = (id: string, manifest: RigManifest, base: string): void => {
    if (!/^built-[a-z0-9-]+$/.test(id) || manifest.library !== id) throw new RigError(`LibraryRig: ${id} is not a built character's library`);
    BUILT[id] = { manifest, base: base.replace(/\/+$/, '') };
};
export const registerCast = (cast: { built?: Record<string, { manifest: RigManifest; base: string }> } | null | undefined): void => {
    for (const [id, b] of Object.entries((cast && cast.built) || {})) if (!BUILT[id]) registerBuilt(id, b.manifest, b.base);
};

/** The parts manifest of an installed library (or a registered built character's). */
export const getLibrary = (id: string): RigManifest => {
    const m = LIBRARIES[id] || (BUILT[id] && BUILT[id].manifest);
    if (!m) throw new RigError(`LibraryRig: no character library "${id}" is installed (installed: ${Object.keys(LIBRARIES).join(', ')}); run python3 tools/rig_library.py build`);
    return m;
};

export const libraryIds = (): string[] => [...Object.keys(LIBRARIES), ...Object.keys(BUILT)];

/** A library file -> its bundled URL (frames libraries). */
export const libraryAsset = (id: string): AssetUrl => (file: string) => {
    if (BUILT[id]) return staticFile(`${BUILT[id].base}/${file}`);
    const url = (LIBRARY_FILES[id] || {})[file];
    if (!url) throw new RigError(`LibraryRig: ${id} has no bundled file ${file}; run python3 tools/rig_library.py build`);
    return url;
};

const RemotionImg: ImgLike = ({ src, alt, style }) => <Img src={src} alt={alt} style={style} />;

export const LibraryRig: React.FC<LibraryRigProps> = ({ library, ...rest }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const uid = useId();
    return <RigFigure manifest={getLibrary(library)} frame={frame} uid={uid} fps={fps} assetUrl={libraryAsset(library)} Img={RemotionImg} {...rest} />;
};

export const LibraryActor: React.FC<LibraryActorProps> = ({ library, ...rest }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const uid = useId();
    return <RigActor manifest={getLibrary(library)} frame={frame} uid={uid} fps={fps} assetUrl={libraryAsset(library)} Img={RemotionImg} {...rest} />;
};

export type FigureRigProps = Omit<RigFigureProps, 'manifest' | 'frame' | 'uid'> & {
    /** A figure spec (characters.json → figures; tools/look_figures.py). */
    spec: FigureSpec;
};
export type FigureActorProps = Omit<RigActorProps, 'manifest' | 'frame' | 'uid' | 'fps'> & { spec: FigureSpec };

export const FigureRig: React.FC<FigureRigProps> = ({ spec, ...rest }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const uid = useId();
    return <RigFigure manifest={figureManifest(spec)} frame={frame} uid={uid} fps={fps} {...rest} />;
};

export const FigureActor: React.FC<FigureActorProps> = ({ spec, ...rest }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const uid = useId();
    return <RigActor manifest={figureManifest(spec)} frame={frame} uid={uid} fps={fps} {...rest} />;
};
