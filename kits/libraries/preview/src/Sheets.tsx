// Contact sheets for checking a library: every part of one part type, drawn on
// the library's default character with its anchors marked (red = joints,
// blue = the sway pivot). One sheet per library and part type, made from the
// manifest, so a new library gets sheets without code changes.
import React from 'react';
import { AbsoluteFill } from 'remotion';
import { LibraryRig, getLibrary, rootType } from '../../LibraryRig';

const Label: React.FC<{ children: React.ReactNode }> = ({ children }) => (
    <div style={{ font: '600 20px Helvetica, Arial, sans-serif', color: '#333', textAlign: 'center', marginTop: 6 }}>{children}</div>
);

export const SHEET_COLS = 8;
export const sheetSize = (library: string, type: string) => {
    const n = Object.keys(getLibrary(library).parts[type]).length;
    return { width: 3000, height: Math.max(1, Math.ceil(n / SHEET_COLS)) * 520 + 80 };
};

export const PartSheet: React.FC<{ library: string; type: string }> = ({ library, type }) => {
    const m = getLibrary(library);
    const root = rootType(m);
    const ids = Object.keys(m.parts[type]);
    return (
        <AbsoluteFill style={{ background: '#F4F1EA', padding: 30, display: 'grid', gridTemplateColumns: `repeat(${SHEET_COLS}, 1fr)`, gap: 18, alignContent: 'start' }}>
            {ids.map((pid) => {
                let parts = { ...m.defaults, [type]: pid };
                if (m.face && type === m.face.type) parts = { ...parts };
                // a root part from another family keeps the rest of the default character
                if (type === root.id) parts[root.id] = pid;
                // fit the column: a wide family (a bust, a wheelchair) draws shorter
                const [, , vw, vh] = m.families[m.parts[root.id][parts[root.id]].family || ''].view;
                const h = Math.min(440, (330 * vh) / vw);
                return (
                    <div key={pid} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                        <LibraryRig library={library} parts={parts} height={h} sway={0} blink={false} debug />
                        <Label>{pid}</Label>
                    </div>
                );
            })}
        </AbsoluteFill>
    );
};

/** A frames library's actions on its default character: every frame of every action, named. */
export const actionSheetSize = (library: string) => {
    const m = getLibrary(library);
    const n = Object.values(m.actions || {}).reduce((k, a) => k + (a.frames || []).length, 0);
    return { width: 3000, height: Math.max(1, Math.ceil(n / 12)) * 330 + 80 };
};

export const ActionSheet: React.FC<{ library: string }> = ({ library }) => {
    const m = getLibrary(library);
    const cells: Array<[string, number]> = [];
    for (const [id, a] of Object.entries(m.actions || {})) (a.frames || []).forEach((_, i) => cells.push([id, i]));
    return (
        <AbsoluteFill style={{ background: '#F4F1EA', padding: 30, display: 'grid', gridTemplateColumns: 'repeat(12, 1fr)', gap: 12, alignContent: 'start' }}>
            {cells.map(([id, i]) => (
                <div key={`${id}-${i}`} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', borderBottom: '2px solid #bbb' }}>
                    <LibraryRig library={library} parts={{ ...m.defaults }} action={id} actionStep={i} height={256} sway={0} debug />
                    <Label>{id}{(m.actions?.[id].frames || []).length > 1 ? ` ${i + 1}` : ''}</Label>
                </div>
            ))}
        </AbsoluteFill>
    );
};
