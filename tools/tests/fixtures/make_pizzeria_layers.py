#!/usr/bin/env python3
"""Draws the test background for "Extra Cheese, Extra Fear": the pizzeria street at night, as the FOUR layers the
backgrounds prompt asks for (tools/backgrounds.py), 1536 x 1024, the horizon at 58 % down. Claude drew it in code
(SVG) for the checks; it is not a ChatGPT picture. Like real uploads it mixes the two ways ChatGPT answers: the
middle and ground layers on plain white (keyed out by the build), the foreground prop on transparency.

    python3 tools/tests/fixtures/make_pizzeria_layers.py --out-dir tools/tests/fixtures/pizzeria
"""
import argparse
import os
import random
import subprocess
import tempfile

W, H = 1536, 1024
HZ = round(0.58 * H)          # the horizon line (594)
INK = "#0b0d1f"
SW = 5


def svg(body, bg=None):
    rect = f'<rect width="{W}" height="{H}" fill="{bg}"/>' if bg else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{rect}{body}</svg>'


def sky():
    rnd = random.Random(7)
    s = ('<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d1033"/>'
         '<stop offset="0.55" stop-color="#26205a"/><stop offset="0.8" stop-color="#4a2c6e"/><stop offset="1" stop-color="#5b3576"/></linearGradient>'
         '<radialGradient id="m" cx="0.5" cy="0.5" r="0.5"><stop offset="0.55" stop-color="#fff4c8" stop-opacity="0.55"/><stop offset="1" stop-color="#fff4c8" stop-opacity="0"/></radialGradient></defs>')
    s += f'<rect width="{W}" height="{H}" fill="url(#g)"/>'
    for _ in range(90):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, HZ * 0.75), rnd.choice((1.2, 1.6, 2.2))
        s += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="#fff8e0" opacity="{rnd.uniform(0.5, 0.95):.2f}"/>'
    s += '<circle cx="1180" cy="170" r="120" fill="url(#m)"/>'
    s += f'<circle cx="1180" cy="170" r="62" fill="#fff1c1" stroke="{INK}" stroke-width="3"/>'
    s += '<circle cx="1160" cy="150" r="11" fill="#f0dfa6"/><circle cx="1203" cy="190" r="8" fill="#f0dfa6"/>'
    # the far skyline: flat dark towers with a few lit windows, sitting on the horizon (and below it, under the street)
    x = -20
    while x < W:
        w, h = rnd.randint(70, 150), rnd.randint(110, 300)
        s += f'<rect x="{x}" y="{HZ - h}" width="{w}" height="{h + 400}" fill="#1b1a44"/>'
        for wy in range(HZ - h + 18, HZ - 10, 26):
            for wx in range(x + 12, x + w - 12, 22):
                if rnd.random() < 0.18:
                    s += f'<rect x="{wx}" y="{wy}" width="8" height="11" fill="#e9b85a" opacity="0.8"/>'
        x += w + rnd.randint(-10, 14)
    return svg(s)


def _windows(x0, y0, cols, rows, dx, dy, lit, rnd, w=46, h=58):
    s = ""
    for r in range(rows):
        for c in range(cols):
            on = rnd.random() < lit
            s += (f'<rect x="{x0 + c * dx}" y="{y0 + r * dy}" width="{w}" height="{h}" rx="4" fill="{"#ffd36b" if on else "#2c2f5c"}" '
                  f'stroke="{INK}" stroke-width="{SW - 1}"/>')
            s += f'<path d="M {x0 + c * dx + w / 2} {y0 + r * dy} V {y0 + r * dy + h}" stroke="{INK}" stroke-width="3"/>'
    return s


def mid():
    rnd = random.Random(11)
    s = ""
    # left: a tall brick apartment block
    s += f'<rect x="0" y="150" width="430" height="{HZ - 150}" fill="#7a3b46" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="-10" y="132" width="452" height="26" fill="#5d2a35" stroke="{INK}" stroke-width="{SW}"/>'
    s += _windows(38, 200, 5, 4, 80, 92, 0.45, rnd)
    s += f'<rect x="150" y="{HZ - 120}" width="110" height="120" fill="#3a1d28" stroke="{INK}" stroke-width="{SW}"/>'
    # the pizzeria: cream front, red-white awning, big window, door, the neon sign on top
    px0, px1 = 430, 1030
    s += f'<rect x="{px0}" y="250" width="{px1 - px0}" height="{HZ - 250}" fill="#e9d7b0" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="{px0 - 8}" y="236" width="{px1 - px0 + 16}" height="22" fill="#c9b28a" stroke="{INK}" stroke-width="{SW}"/>'
    # the neon sign "EXTRA CHEESE" (pink tubes on a dark board) and a slice
    s += f'<rect x="510" y="282" width="440" height="96" rx="14" fill="#231a3a" stroke="{INK}" stroke-width="{SW}"/>'
    s += ('<text x="730" y="346" text-anchor="middle" font-family="Arial Black, Arial, sans-serif" font-weight="900" font-size="50" '
          'fill="#ff5fb0" stroke="#ffd1ea" stroke-width="2" letter-spacing="3">EXTRA CHEESE</text>')
    # the awning: stripes under one outline
    ay0, ay1 = 400, 462
    stripes = ""
    for i, x in enumerate(range(px0 - 10, px1 + 10, 40)):
        stripes += f'<rect x="{x}" y="{ay0}" width="40" height="{ay1 - ay0}" fill="{"#d7263d" if i % 2 == 0 else "#fff6ea"}"/>'
    s += f'<clipPath id="aw"><path d="M {px0 - 14} {ay0} H {px1 + 14} L {px1 + 4} {ay1} H {px0 - 4} Z"/></clipPath>'
    s += f'<g clip-path="url(#aw)">{stripes}</g>'
    s += f'<path d="M {px0 - 14} {ay0} H {px1 + 14} L {px1 + 4} {ay1} H {px0 - 4} Z" fill="none" stroke="{INK}" stroke-width="{SW}"/>'
    for x in range(px0, px1, 40):         # the scalloped edge
        s += f'<path d="M {x} {ay1} q 20 22 40 0" fill="{"#d7263d" if ((x - px0) // 40) % 2 == 0 else "#fff6ea"}" stroke="{INK}" stroke-width="4"/>'
    # the shop window (warm light inside), the counter, the door
    s += f'<rect x="470" y="486" width="330" height="{HZ - 486 - 14}" rx="6" fill="#ffcf73" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="490" y="540" width="290" height="20" fill="#b5532a" stroke="{INK}" stroke-width="3"/>'
    s += f'<circle cx="560" cy="520" r="22" fill="#f3a93b" stroke="{INK}" stroke-width="3"/><circle cx="560" cy="520" r="15" fill="#e8562a"/>'
    s += ('<text x="700" y="528" text-anchor="middle" font-family="Arial, sans-serif" font-weight="700" font-size="22" fill="#7a2416">'
          'OPEN LATE</text>')
    s += f'<rect x="840" y="480" width="150" height="{HZ - 480}" fill="#5a2a1e" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="862" y="500" width="106" height="66" rx="4" fill="#ffcf73" stroke="{INK}" stroke-width="4"/>'
    s += f'<circle cx="955" cy="{HZ - 50}" r="6" fill="#f2c14e" stroke="{INK}" stroke-width="2"/>'
    # right: a dark alley gap, then a laundromat in teal with one buzzing sign
    s += f'<rect x="1030" y="330" width="80" height="{HZ - 330}" fill="#151634" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="1110" y="200" width="{W - 1100}" height="{HZ - 200}" fill="#2f6b73" stroke="{INK}" stroke-width="{SW}"/>'
    s += _windows(1145, 240, 4, 2, 95, 96, 0.4, rnd)
    s += f'<rect x="1150" y="456" width="340" height="{HZ - 456 - 10}" rx="6" fill="#9be0e6" stroke="{INK}" stroke-width="{SW}"/>'
    for i in range(4):
        s += f'<circle cx="{1195 + i * 82}" cy="{HZ - 70}" r="30" fill="#e6f7f8" stroke="{INK}" stroke-width="4"/><circle cx="{1195 + i * 82}" cy="{HZ - 70}" r="18" fill="#6fb6c0"/>'
    s += f'<rect x="1190" y="410" width="260" height="38" rx="8" fill="#1d2140" stroke="{INK}" stroke-width="4"/>'
    s += ('<text x="1320" y="438" text-anchor="middle" font-family="Arial Black, Arial, sans-serif" font-size="26" fill="#7ff3ff">'
          'SPIN CITY</text>')
    return svg(s, "#ffffff")


def ground():
    rnd = random.Random(3)
    curb = HZ + 120
    s = f'<rect x="0" y="{HZ}" width="{W}" height="{curb - HZ}" fill="#8d86a6" stroke="{INK}" stroke-width="{SW}"/>'
    for x in range(-40, W + 40, 150):     # sidewalk slabs in perspective
        s += f'<path d="M {x + 40} {HZ} L {x} {curb}" stroke="#6d6688" stroke-width="4"/>'
    s += f'<path d="M 0 {HZ + 58} H {W}" stroke="#6d6688" stroke-width="3"/>'
    s += f'<rect x="-10" y="{curb}" width="{W + 20}" height="16" fill="#b7b0cc" stroke="{INK}" stroke-width="{SW}"/>'
    s += f'<rect x="-10" y="{curb + 16}" width="{W + 20}" height="{H - curb - 16 + 10}" fill="#2a2846" stroke="{INK}" stroke-width="{SW}"/>'
    for x in range(30, W, 230):            # lane dashes
        s += f'<path d="M {x} {curb + 150} h 120" stroke="#e8d27a" stroke-width="10" stroke-linecap="round"/>'
    # puddles that catch the neon (pink) and the shop window (yellow)
    for cx, cy, rx, col in ((640, curb + 80, 120, "#ff7cc4"), (1100, curb + 250, 160, "#ffd36b"), (260, curb + 300, 100, "#7ff3ff")):
        s += f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{rx * 0.18:.0f}" fill="#3d3a68" stroke="{INK}" stroke-width="3"/>'
        s += f'<ellipse cx="{cx - rx * 0.2:.0f}" cy="{cy}" rx="{rx * 0.45:.0f}" ry="{rx * 0.06:.0f}" fill="{col}" opacity="0.7"/>'
    for _ in range(14):                    # cracks
        x, y = rnd.uniform(40, W - 40), rnd.uniform(HZ + 15, curb - 10)
        s += f'<path d="M {x:.0f} {y:.0f} l {rnd.uniform(-20, 20):.0f} {rnd.uniform(4, 12):.0f} l {rnd.uniform(-14, 14):.0f} {rnd.uniform(3, 9):.0f}" stroke="#5c5578" stroke-width="2.5" fill="none"/>'
    return svg(s, "#ffffff")


def fore():
    """A red fire hydrant close to the camera at the left edge, standing on the bottom edge."""
    x0, base = 60, H + 10
    s = f'<g transform="translate(40 {H * 0.3:.0f}) scale(0.72)" stroke="{INK}" stroke-width="{SW + 2}" stroke-linejoin="round">'
    s += f'<path d="M {x0 + 30} {base} L {x0 + 40} 640 L {x0 + 230} 640 L {x0 + 240} {base} Z" fill="#c8202e"/>'
    s += f'<path d="M {x0 + 60} 640 V {base}" stroke="#ff6b6b" stroke-width="14" fill="none"/>'
    s += f'<rect x="{x0 + 20}" y="612" width="230" height="38" rx="10" fill="#e23440"/>'
    s += f'<path d="M {x0 + 50} 612 C {x0 + 50} 520, {x0 + 220} 520, {x0 + 220} 612 Z" fill="#e23440"/>'
    s += f'<rect x="{x0 + 115}" y="500" width="40" height="40" rx="6" fill="#b51d2a"/>'
    s += f'<rect x="{x0 - 20}" y="700" width="70" height="70" rx="10" fill="#e23440"/><circle cx="{x0 - 20}" cy="735" r="22" fill="#f2c14e"/>'
    s += f'<rect x="{x0 + 220}" y="700" width="70" height="70" rx="10" fill="#e23440"/><circle cx="{x0 + 292}" cy="735" r="22" fill="#f2c14e"/>'
    s += f'<rect x="{x0 + 90}" y="790" width="90" height="90" rx="12" fill="#f2c14e"/><circle cx="{x0 + 135}" cy="835" r="24" fill="#c99a2e"/>'
    s += f'<path d="M {x0 + 190} 660 C {x0 + 210} 760, {x0 + 214} 880, {x0 + 206} 1000" stroke="#ffffff" stroke-opacity="0.35" stroke-width="12" fill="none" stroke-linecap="round"/>'
    s += "</g>"
    return svg(s)


def shoot(svg_text, png, transparent):
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "l.svg")
        with open(src, "w") as fh:
            fh.write(svg_text)
        html = os.path.join(tmp, "l.html")
        with open(html, "w") as fh:
            fh.write(f'<html><body style="margin:0;background:transparent"><img src="l.svg" width="{W}" height="{H}"></body></html>')
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/u", f"--window-size={W},{H}",
                        f"--default-background-color={'00000000' if transparent else 'ffffffff'}", f"--screenshot={os.path.abspath(png)}",
                        "file://" + html], check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    for name, fn, transparent in (("sky", sky, False), ("mid", mid, False), ("ground", ground, False), ("fore", fore, True)):
        shoot(fn(), os.path.join(a.out_dir, f"{name}.png"), transparent)
        print(os.path.join(a.out_dir, f"{name}.png"))


if __name__ == "__main__":
    main()
