#!/usr/bin/env python3
"""Draws the test props sheet for "Rico rides a red delivery scooter" (tools/custom_action.py's layout: row 1 the
gripping hand, row 2 the scooter without its wheels and one wheel), in Rico's colors and outline. Claude drew it in
code (SVG) for the checks; it is not a ChatGPT picture.

    python3 tools/tests/fixtures/make_rico_scooter_sheet.py --svg s.svg --png rico-scooter-sheet.png
"""
import argparse
import os
import subprocess
import tempfile

W, H = 1536, 1024
INK, SKIN, SKIN_SH, RED, RED_SH, CREAM, METAL, TIRE, HUB, GOLD = (
    "#060918", "#fcaa6b", "#e08a50", "#ce1e28", "#9e1520", "#f2e6c8", "#b9bec8", "#22232b", "#8b909c", "#f2b33d")
SW = 7


def p(d, fill, sw=SW, extra=""):
    return f'<path d="{d}" fill="{fill}" stroke="{INK}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round" {extra}/>'


def hand_grip():
    """A fist closed around a bar, side view, the wrist at the top (78 x 96)."""
    s = p("M 22,6 L 56,6 L 58,40 C 70,44 76,58 74,72 C 72,88 56,96 38,94 C 20,92 6,82 6,64 C 6,50 14,42 22,38 Z", SKIN)
    s += f'<path d="M 18,58 C 30,62 48,62 62,58 M 16,72 C 30,76 50,76 66,70" stroke="{INK}" stroke-width="4" fill="none" stroke-linecap="round"/>'
    s += p("M 52,46 C 64,44 70,52 66,60 C 60,64 52,60 50,54 Z", SKIN_SH, 4)
    return s, (80, 100)


def scooter_body():
    """A red delivery scooter (Vespa-like) WITHOUT wheels, side view facing right (720 x 470)."""
    s = ""
    # the rear: body shell over the back wheel, the seat on top, the delivery box behind
    s += p("M 40,250 L 160,250 L 160,140 L 40,140 Z", RED)                                       # delivery box
    s += f'<rect x="58" y="160" width="84" height="62" rx="8" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>'
    s += f'<circle cx="100" cy="191" r="20" fill="{GOLD}" stroke="{INK}" stroke-width="4"/>'
    s += f'<path d="M 92,182 L 108,182 L 100,200 Z" fill="{RED}" stroke="{INK}" stroke-width="3"/>'    # a pizza slice logo
    s += p("M 150,270 C 150,230 190,212 240,212 L 400,212 C 430,212 440,232 440,260 L 440,330 C 440,372 400,392 330,392 "
           "L 200,392 C 160,392 140,370 140,330 Z", RED)                                          # the rear shell
    s += p("M 210,214 C 210,190 230,176 260,176 L 380,176 C 410,176 424,192 420,214 Z", "#2b2b36")  # the seat
    s += f'<path d="M 170,300 C 200,280 300,276 420,286" stroke="{RED_SH}" stroke-width="10" fill="none" stroke-linecap="round"/>'
    # the footboard and the front shield
    s += p("M 420,360 L 560,360 L 560,392 L 420,392 Z", "#3a3a46")
    s += p("M 540,392 C 530,300 540,200 580,120 L 610,120 C 600,200 596,300 610,392 Z", RED)       # the leg shield
    s += p("M 586,120 L 640,40 L 656,46 L 606,126 Z", METAL, 5)                                  # the steering column
    s += p("M 600,30 L 700,30 C 712,30 712,48 700,48 L 600,48 Z", "#2b2b36", 5)                  # the handlebar
    s += f'<circle cx="652" cy="58" r="16" fill="{CREAM}" stroke="{INK}" stroke-width="5"/>'      # the headlight
    s += p("M 610,300 C 650,300 690,330 700,390 L 640,390 C 636,360 624,340 604,334 Z", RED)      # the front mudguard and fork
    s += f'<path d="M 652,340 L 672,420" stroke="{METAL}" stroke-width="12" stroke-linecap="round"/>'
    s += f'<path d="M 652,340 L 672,420" stroke="{INK}" stroke-width="3" stroke-linecap="round" fill="none"/>'
    s += f'<path d="M 470,252 L 470,392" stroke="{RED_SH}" stroke-width="0"/>'
    return s, (720, 440)


def wheel():
    s = f'<circle cx="70" cy="70" r="64" fill="{TIRE}" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<circle cx="70" cy="70" r="34" fill="{HUB}" stroke="{INK}" stroke-width="5"/>'
    s += "".join(f'<path d="M 70,70 L {70 + 30 * c:.1f},{70 + 30 * d:.1f}" stroke="{INK}" stroke-width="4"/>'
                 for c, d in ((1, 0), (-0.5, 0.866), (-0.5, -0.866)))
    s += f'<circle cx="70" cy="70" r="8" fill="{INK}"/>'
    return s, (140, 140)


def sheet():
    out = []
    rows = [[hand_grip()], [scooter_body(), wheel()]]
    y, scale = 70, 1.15
    for row in rows:
        ws = [r[1][0] * scale for r in row]
        hs = [r[1][1] * scale for r in row]
        gap = (W - sum(ws)) / (len(row) + 1)
        x = gap
        rh = max(hs)
        for (body, _), w, h in zip(row, ws, hs):
            out.append(f'<g transform="translate({x:.1f},{y + (rh - h) / 2:.1f}) scale({scale})">{body}</g>')
            x += w + gap
        y += rh + 90
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}"><rect width="{W}" height="{H}" fill="#fff"/>{"".join(out)}</svg>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--png")
    a = ap.parse_args()
    with open(a.svg, "w") as fh:
        fh.write(sheet())
    if a.png:
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}", f"--window-size={W},{H}",
                            "--default-background-color=ffffffff", f"--screenshot={os.path.abspath(a.png)}", "file://" + os.path.abspath(a.svg)],
                           check=True, capture_output=True)


if __name__ == "__main__":
    main()
