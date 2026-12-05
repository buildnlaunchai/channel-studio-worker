// The text guard (6 Dec 2026): while Remotion renders, it looks at what the browser actually drew and reports any
// text that sticks out of its card, plate, chip or box, or out of the frame, as a "[ytch-text]" console line.
// tools/stills_review.py shoot collects those lines per still into text-problems.json, and tools/shot_check.py
// --stills refuses the stills until they are gone, so a person never has to point at overflowing text again.
// It only reads the page: it never changes a frame, never delays a render, and any error inside it is swallowed.
import { getRemotionEnvironment } from 'remotion';

type Rect = { left: number; top: number; right: number; bottom: number; width: number; height: number };
export type TextProblem = { kind: 'out_of_box' | 'out_of_frame'; text: string; by: number; side: string; box?: number[] };

const TOL = 2;                 // px of slack (antialiasing, italics)

const visible = (el: Element): boolean => {
    for (let e: Element | null = el; e; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.05) return false;
    }
    return true;
};

const alpha = (c: string): number => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return c === 'transparent' ? 0 : 1;
    const p = m[1].split(',').map((s) => parseFloat(s));
    return p.length > 3 ? p[3] : 1;
};

/** The element that visually holds a text: the nearest ancestor with a fill, a picture, a border or a clip, that is
 *  smaller than the frame (a full-frame background is not a box). */
const holder = (el: Element, vw: number, vh: number): Element | null => {
    for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) {
        const r = e.getBoundingClientRect();
        if (r.width >= vw * 0.95 && r.height >= vh * 0.95) return null;
        if (r.width < 4 || r.height < 4) continue;
        const cs = getComputedStyle(e);
        const filled = alpha(cs.backgroundColor) > 0.15 || (cs.backgroundImage && cs.backgroundImage !== 'none');
        const bordered = ['Top', 'Right', 'Bottom', 'Left'].some((s) => parseFloat((cs as any)[`border${s}Width`]) > 0 && alpha((cs as any)[`border${s}Color`]) > 0.15);
        if (filled || bordered || e.hasAttribute('data-fit-box') || e.hasAttribute('data-box')) return e;
    }
    return null;
};

const textRect = (el: Element): Rect | null => {
    const range = document.createRange();
    let rect: Rect | null = null;
    el.childNodes.forEach((n) => {
        if (n.nodeType !== Node.TEXT_NODE || !(n.textContent || '').trim()) return;
        range.selectNodeContents(n);
        for (const r of Array.from(range.getClientRects())) {
            if (r.width < 1 || r.height < 1) continue;
            rect = rect ? { left: Math.min(rect.left, r.left), top: Math.min(rect.top, r.top), right: Math.max(rect.right, r.right), bottom: Math.max(rect.bottom, r.bottom), width: 0, height: 0 } : { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: 0, height: 0 };
        }
    });
    if (rect) { (rect as Rect).width = (rect as Rect).right - (rect as Rect).left; (rect as Rect).height = (rect as Rect).bottom - (rect as Rect).top; }
    return rect;
};

const sticksOut = (t: Rect, b: Rect): { by: number; side: string } | null => {
    const d = { left: b.left - t.left, right: t.right - b.right, top: b.top - t.top, bottom: t.bottom - b.bottom };
    let side = '', by = 0;
    for (const [k, v] of Object.entries(d)) if (v > by) { by = v; side = k; }
    // only text that is in the box and runs out of it (a label beside a card is not "in" it): its centre, its start
    // or its end is inside the box
    const cy = (t.top + t.bottom) / 2;
    const inY = cy > b.top && cy < b.bottom;
    const pts = [(t.left + t.right) / 2, t.left + Math.min(8, t.width / 4), t.right - Math.min(8, t.width / 4)];
    const inside = inY && pts.some((x) => x > b.left && x < b.right);
    return inside && by > TOL ? { by: Math.round(by), side } : null;
};

/** Every text that sticks out of its box or the frame, on the page as it is now. */
export const scanText = (root: Document = document): TextProblem[] => {
    const vw = root.documentElement.clientWidth || window.innerWidth, vh = root.documentElement.clientHeight || window.innerHeight;
    const out: TextProblem[] = [];
    const frame: Rect = { left: 0, top: 0, right: vw, bottom: vh, width: vw, height: vh };
    root.querySelectorAll('body *').forEach((el) => {
        if (el.closest('svg') && el.tagName.toLowerCase() !== 'text' && el.tagName.toLowerCase() !== 'tspan') return;
        const isSvgText = el.tagName.toLowerCase() === 'text';
        const own = Array.from(el.childNodes).some((n) => n.nodeType === Node.TEXT_NODE && (n.textContent || '').trim());
        if (!own && !isSvgText) return;
        if (!visible(el)) return;
        const text = (el.textContent || '').trim().slice(0, 60);
        const t = isSvgText ? (el.getBoundingClientRect() as Rect) : textRect(el);
        if (!t || t.width < 2) return;
        const f = sticksOut(t, frame);
        if (f && t.right > 0 && t.left < vw) out.push({ kind: 'out_of_frame', text, ...f });
        let box: Rect | null = null;
        if (isSvgText) {
            // an SVG label: the <rect> it sits on, in the same group
            const sibs = Array.from(el.parentElement?.children || []).filter((s) => s.tagName.toLowerCase() === 'rect');
            const cx = t.left + Math.min(t.width, 8), cy = (t.top + t.bottom) / 2;
            for (const s of sibs) {
                const r = s.getBoundingClientRect();
                if (cx > r.left && cx < r.right && cy > r.top && cy < r.bottom) { box = r as Rect; break; }
            }
        } else {
            const h = holder(el, vw, vh);
            box = h ? (h.getBoundingClientRect() as Rect) : null;
        }
        if (!box) return;
        const o = sticksOut(t, box);
        if (o) out.push({ kind: 'out_of_box', text, ...o, box: [Math.round(box.left), Math.round(box.top), Math.round(box.width), Math.round(box.height)] });
    });
    return out;
};

let started = false;
export const startTextGuard = () => {
    if (started || typeof window === 'undefined' || typeof document === 'undefined') return;
    try {
        if (!getRemotionEnvironment().isRendering) return;
    } catch { return; }
    started = true;
    let last = '', at = 0;
    const tick = (now: number) => {
        try {
            if (now - at > 120) {
                at = now;
                const probs = scanText();
                const s = JSON.stringify(probs);
                if (s !== last) { last = s; console.warn('[ytch-text] ' + JSON.stringify({ kind: 'scan', problems: probs })); }
            }
        } catch { /* the guard never breaks a render */ }
        requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
};

startTextGuard();
