import React from 'react';
import { Composition, Still } from 'remotion';
import { FREE_POSE_FRAMES, FreePosePreview } from './FreePose';

import { getLibrary, libraryIds } from '../../LibraryRig';
import { PartSheet, sheetSize } from './Sheets';
import { CAST_FRAMES, CastPreview, LIBRARIES_FRAMES, LibrariesPreview } from './Preview';
import { FOOT_FRAMES, FootCheck, MOTION_FRAMES, MotionPreview } from './Motion';
import { ActionSheet, actionSheetSize } from './Sheets';
import { CLOSEUP_SETS, RigCloseups, closeupSize } from './Closeups';
import { ExpressionSheet, RIG_FOOT_FRAMES, RIG_FRAMES, RigActionSheet, RigFinalSheet, RigFootCheck, RigPreview, expressionSheetSize, rigActionSheetSize, rigFinalSheetSize } from './Rig';
import { FIGURES_FRAMES, FiguresFaces, FiguresPreview, FiguresSheet } from './Figures';
import { LOCATION_REEL, LOCATION_STILL, LocationReel, LocationStill, locationReelFrames, type LocationProps } from './Location';
import { ACTION_STILL, ActionStill, type ActionStillProps, CHARACTER_SHEET, CharacterReel, CharacterSheet, CharacterThumb, LipSyncStrip, MOVE_SHEET, MoveSheet, type MoveSheetProps, REEL, SvgSheet, reelFrames, stripSize, type ReelProps, type SheetProps, type StripProps, type ThumbProps } from './Character';

export const RemotionRoot: React.FC = () => (
    <>
        <Composition id="LibrariesPreview" component={LibrariesPreview} durationInFrames={LIBRARIES_FRAMES} fps={30} width={1920} height={1080} />
        <Composition id="CastPreview" component={CastPreview} durationInFrames={CAST_FRAMES} fps={30} width={1080} height={1920} />
        <Composition id="FreePosePreview" component={FreePosePreview} durationInFrames={FREE_POSE_FRAMES} fps={30} width={1920} height={1080} />
        <Composition id="MotionPreview" component={MotionPreview} durationInFrames={MOTION_FRAMES} fps={30} width={1920} height={1080} />
        <Composition id="FiguresPreview" component={FiguresPreview} durationInFrames={FIGURES_FRAMES} fps={30} width={1920} height={1080} />
        {/* contract 28: a new character's still preview, thumbnails, lip-sync strip (render-character.mjs passes the props) */}
        <Still id="MoveSheet" component={MoveSheet} {...MOVE_SHEET} defaultProps={{ library: 'caparison-rigs', moves: [] } as MoveSheetProps} />
        <Still id="CharacterSheet" component={CharacterSheet} {...CHARACTER_SHEET} defaultProps={{ library: 'caparison-rigs' } as SheetProps} />
        <Still id="ActionStill" component={ActionStill} {...ACTION_STILL} defaultProps={{ library: 'caparison-rigs', action: 'point' } as ActionStillProps} />
        <Composition id="CharacterReel" component={CharacterReel} width={REEL.width} height={REEL.height} fps={REEL.fps} durationInFrames={300}
            defaultProps={{ library: 'caparison-rigs' } as ReelProps}
            calculateMetadata={({ props }) => ({ durationInFrames: reelFrames(props as ReelProps) })} />
        {/* hub batch 1: a channel's background (a location): its still preview and a reel with the cast in it */}
        <Still id="LocationStill" component={LocationStill} {...LOCATION_STILL} defaultProps={{} as LocationProps} />
        <Composition id="LocationReel" component={LocationReel} width={LOCATION_REEL.width} height={LOCATION_REEL.height} fps={LOCATION_REEL.fps}
            durationInFrames={240} defaultProps={{} as LocationProps}
            calculateMetadata={({ props }) => ({ durationInFrames: locationReelFrames(props as LocationProps) })} />
        <Still id="CharacterThumb" component={CharacterThumb} width={400} height={540} defaultProps={{ library: 'caparison-rigs' } as ThumbProps}
            calculateMetadata={({ props }) => ({ width: (props as ThumbProps).height ? Math.round(((props as ThumbProps).height as number) * 0.78) : 400,
                                                height: ((props as ThumbProps).height || 512) + 28 })} />
        <Still id="LipSyncStrip" component={LipSyncStrip} width={2440} height={1900} defaultProps={{ library: 'caparison-rigs', seconds: 2 } as StripProps}
            calculateMetadata={({ props }) => stripSize(props as StripProps)} />
        <Still id="SvgSheet" component={SvgSheet} width={1024} height={1536} defaultProps={{ file: 'sheet.svg' }} />
        <Still id="FiguresSheet" component={FiguresSheet} width={1400} height={2400} />
        <Still id="FiguresFaces" component={FiguresFaces} width={1420} height={1160} />
        <Composition id="FootCheck" component={FootCheck} durationInFrames={FOOT_FRAMES} fps={30} width={1920} height={600} />
        <Composition id="RigPreview" component={RigPreview} durationInFrames={RIG_FRAMES} fps={30} width={1920} height={1080} />
        {Object.keys(CLOSEUP_SETS).map((set) => (
            <Still key={`closeup-${set}`} id={`RigCloseups-${set}`} component={RigCloseups} defaultProps={{ set }} {...closeupSize(set)} />
        ))}
        <Composition id="RigFootCheck" component={RigFootCheck} durationInFrames={RIG_FOOT_FRAMES} fps={30} width={1920} height={600} />
        {libraryIds().filter((lib) => getLibrary(lib).kind === 'rig').map((lib) => (
            <React.Fragment key={`${lib}-rig`}>
                <Still id={`Sheet-${lib}-expressions`} component={ExpressionSheet} defaultProps={{ library: lib }} {...expressionSheetSize()} />
                <Still id={`Sheet-${lib}-actions`} component={RigActionSheet} defaultProps={{ library: lib }} {...rigActionSheetSize(lib)} />
                <Still id={`Sheet-${lib}-final`} component={RigFinalSheet} defaultProps={{ library: lib }} {...rigFinalSheetSize()} />
            </React.Fragment>
        ))}
        {libraryIds().filter((lib) => getLibrary(lib).actions && getLibrary(lib).kind === 'frames').map((lib) => (
            <Still key={`${lib}-actions`} id={`Sheet-${lib}-actions`} component={ActionSheet} defaultProps={{ library: lib }} {...actionSheetSize(lib)} />
        ))}
        {libraryIds().flatMap((lib) => getLibrary(lib).types.map((t) => {
            const { width, height } = sheetSize(lib, t.id);
            return (
                <React.Fragment key={`${lib}-${t.id}`}>
                    <Still id={`Sheet-${lib}-${t.id.replace(/_/g, '-')}`} component={PartSheet}
                        defaultProps={{ library: lib, type: t.id }} width={width} height={height} />
                </React.Fragment>
            );
        }))}
    </>
);
