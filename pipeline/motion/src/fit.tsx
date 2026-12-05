// Text that can never leave its box (6 Dec 2026). The old <FitBox> estimated glyph widths, so a heavy or condensed
// font ("LAUNCH ORDER" on a card) still ran past the card's edge. <Fit> MEASURES what the browser drew, after the
// fonts are in, and shrinks its content until it fits, with padding:
//
//   <Fit w={220} h={60}><span style={{ fontSize: 34, fontWeight: 800 }}>LAUNCH ORDER</span></Fit>
//   <Fit w={card.w - 24} h={52} align="left" min={0.55}>{title}</Fit>
//
// Put EVERY text that sits inside a card, plate, chip, label, button, sign, panel or box in <Fit> (or <FitBox>,
// which now measures too). It wraps nothing by itself: give it the box's inner size. When even `min` (the smallest
// scale, default 0.5) is not enough, it logs "[ytch-text]" so the stills check names the shot: shorten the words.
import React, { useLayoutEffect, useRef, useState } from 'react';

export type FitProps = {
    w: number; h: number;
    /** smallest scale allowed (0-1); below it the text is too long for the box and is reported */
    min?: number;
    /** inner padding in px on every side, so text never touches the edge */
    pad?: number;
    align?: 'center' | 'left' | 'right';
    valign?: 'center' | 'top' | 'bottom';
    style?: React.CSSProperties;
    children: React.ReactNode;
};

/** The scale that makes content (cw x ch) fit a box (bw x bh); 1 when it already fits. */
export const fitScale = (cw: number, ch: number, bw: number, bh: number): number => {
    if (!(cw > 0 && ch > 0) || !(bw > 0 && bh > 0)) return 1;
    return Math.min(1, bw / cw, bh / ch);
};

export const Fit: React.FC<FitProps> = ({ w, h, min = 0.5, pad = 6, align = 'center', valign = 'center', style, children }) => {
    const inner = useRef<HTMLDivElement>(null);
    const [scale, setScale] = useState(1);
    const bw = Math.max(1, w - 2 * pad), bh = Math.max(1, h - 2 * pad);
    useLayoutEffect(() => {
        const el = inner.current;
        if (!el) return;
        // measured unscaled: the content's natural size as the browser laid it out
        const s = fitScale(el.scrollWidth, el.scrollHeight, bw, bh);
        const next = Math.max(min, s);
        if (Math.abs(next - scale) > 0.002) setScale(next);
        if (s < min) {
            try {
                console.warn('[ytch-text] ' + JSON.stringify({ kind: 'too_long', text: (el.textContent || '').trim().slice(0, 80), box: [w, h], needs: Math.round(s * 100) / 100 }));
            } catch { /* logging only */ }
        }
    });
    const jx = align === 'left' ? 'flex-start' : align === 'right' ? 'flex-end' : 'center';
    const jy = valign === 'top' ? 'flex-start' : valign === 'bottom' ? 'flex-end' : 'center';
    return (
        <div data-fit-box="" style={{ position: 'relative', width: w, height: h, overflow: 'hidden', display: 'flex', alignItems: jy, justifyContent: jx, padding: pad, boxSizing: 'border-box', ...style }}>
            <div style={{ transform: `scale(${scale})`, transformOrigin: `${align === 'left' ? 'left' : align === 'right' ? 'right' : 'center'} ${valign === 'top' ? 'top' : valign === 'bottom' ? 'bottom' : 'center'}` }}>
                <div ref={inner} style={{ display: 'inline-block', whiteSpace: 'nowrap', width: 'max-content' }}>{children}</div>
            </div>
        </div>
    );
};
