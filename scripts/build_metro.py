"""Draw a simplified, metro-style (schematic) map of transit through Silver Lake.

Writes site/metro/silver-lake-metro-N.svg and .png, where N is the version given on the command line
(python3 scripts/build_metro.py 3). It refuses to overwrite an existing version: earlier versions are kept as
published, and this file always describes the latest one (see git history for the layout of earlier ones). Hand-laid on a 24px grid with only horizontal, vertical and 45-degree
segments; it is a diagram, not to scale. Routes follow site/transit/data/transit.json (LA Metro GTFS):
B Line on Vermont; 2 on Sunset then Alvarado; 4 on Santa Monica then Sunset; 10 on Melrose, Hoover and Temple;
92 on Glendale Blvd; 93 on Alvarado, Glendale, Riverside and Fletcher; 182 on Fountain, Hyperion, Rowena and
Fletcher to York (its Los Feliz loop is left off). 93 and 182 share Fletcher from Riverside to San Fernando Rd. 92 leaves Glendale at Bellevue, runs southeast below Echo Park Lake and down Edgeware to Temple, then runs with the 10. 93 starts at
Westlake / MacArthur Park. Silver Lake and Ivanhoe reservoirs and Echo Park Lake are drawn as small water shapes.

The PNG is rendered with Playwright's headless Chromium (CHROME overrides the path); old headless mode is
used because the new one subtracts window chrome from --window-size and clips the bottom.
"""
import math
import os
import subprocess
import sys
from pathlib import Path

G = 24            # grid unit, px
D = 10            # spacing between parallel lines, px
W = 7             # line width, px
OUT_DIR = Path(__file__).resolve().parent.parent / "site" / "metro"
CHROME = os.environ.get("CHROME", str(Path.home() / ".cache/ms-playwright/chromium-1140/chrome-linux/chrome"))

# route: (color, label, legend name, grid points, per-segment offset in units of D; + is left of travel)
LINES = {
    "B":   ("#e8382b", "B",   "B Line (subway)",                [(6, 3), (24, 3), (26, 5), (26, 34), (32, 34), (37, 39), (47, 49)], None),
    "2":   ("#ee9638", "2",   "Bus 2 · Sunset / Alvarado",      [(13, 11), (33, 11), (49, 27), (45, 31), (35, 41)], None),
    "4":   ("#3a8a2e", "4",   "Bus 4 · Santa Monica / Sunset",  [(9, 16), (38, 16), (49, 27), (62, 40)], [0, 1, 1]),
    "10":  ("#8e9196", "10",  "Bus 10 · Melrose / Temple",      [(11, 21), (35, 21), (58, 44)], None),
    "93":  ("#3d8ef0", "93",  "Bus 93 · Alvarado / Glendale",   [(37, 40), (37, 33), (46, 24), (49, 27), (56, 20), (56, 8), (60, 4), (62, 2)], [0, 0, 2, 0, 0, 1, 1]),
    "92":  ("#d6338a", "92",  "Bus 92 · Glendale Blvd",         [(52, 2), (52, 35), (55, 38), (55, 41), (58, 44)], [0, 0, 0, 1]),
    # D Line shares the B Line from downtown to Wilshire / Vermont, on its south side, then runs west on Wilshire
    "D":   ("#a05da5", "D",   "D Line (subway)",                [(47, 49), (37, 39), (32, 34), (12, 34)], [1, 1, 1]),
    "182": ("#9a6b3c", "182", "Bus 182 · Fountain / Rowena / Fletcher", [(26, 11), (37, 11), (40, 8), (56, 8), (60, 4), (68, 4)], [-1, 0, 0, 0, 0]),
}
ORDER = ["B", "D", "2", "4", "10", "92", "93", "182"]
DRAW = ["10", "92", "182", "93", "4", "2", "D", "B"]   # bottom to top

# (name, kind, grid point, lines, label side) -- kind: rail = B Line station; stop = one line;
# xfer = parallel lines, drawn as a capsule across them; cross = two lines crossing
STATIONS = [
    ("Vermont / Sunset",         "rail",  (26, 11), ["B"],        "nw"),
    ("Vermont / Santa Monica",   "rail",  (26, 16), ["B"],        "nw"),
    ("Vermont / Beverly",        "rail",  (26, 26), ["B"],        "w"),
    ("Wilshire / Vermont",       "rail",  (26, 34), ["B"],        "nw"),
    ("Westlake / MacArthur Park", "rail", (37, 39), ["B"],        "w"),
    ("Sunset / Hollywood",       "stop",  (33, 11), ["2"],        "n"),
    ("Sunset / Santa Monica",    "xfer",  (38, 16), ["2", "4"],   "ne"),
    ("Sunset / Silver Lake",     "xfer",  (43.5, 21.5), ["2", "4"], "w"),
    ("Sunset / Coronado",        "xfer",  (46, 24), ["2", "4", "93"], "sw"),
    ("Sunset / Alvarado",        "xfer",  (49, 27), ["2", "4", "93"], "w"),
    ("Sunset / Glendale",        "cross", (52, 30), ["4", "92"],  "e"),
    ("Sunset / Echo Park",       "stop",  (58, 36), ["4"],        "ne"),
    ("Temple / Coronado",        "cross", (42, 28), ["10", "93"], "w"),
    ("Temple / Alvarado",        "cross", (45, 31), ["10", "2"],  "e"),
    ("Temple / Glendale",        "stop",  (52, 38), ["10"],       "sw"),
    ("Temple / Edgeware",        "xfer",  (55.5, 41.5), ["10", "92"], "w"),
    ("Rowena / Hyperion",        "stop",  (40, 8),  ["182"],      "n"),
    ("Rowena / Glendale",        "cross", (52, 8),  ["182", "92"], "nw"),
    ("Fletcher / Glendale",      "stop",  (52, 10), ["92"],       "w"),
    ("Silver Lake / Glendale",   "stop",  (52, 12.5), ["92"],       "w"),
    ("San Fernando / Fletcher",  "xfer",  (59.5, 4.5), ["182", "93"], "se"),
    ("Hoover / Clinton",         "stop",  (35, 21), ["10"],       "n"),
    ("Virgil / Melrose",         "stop",  (28, 21), ["10"],       "se"),
    ("Alvarado / Glendale",      "cross", (52, 24), ["92", "93"], "se"),
    ("Riverside / Allesandro",   "stop",  (56, 20), ["93"],       "se"),
    # label set in two lines between the 92 and the 93, leaving room east of the station for the river and the 5
    ("Riverside /\nFletcher",    "xfer",  (56.5, 7.5), ["182", "93"], (55.5, 9.45, "end")),
    ("Eagle Rock / York",        "stop",  (66, 4),  ["182"],      "n"),
]

# street names set along a line: (text, grid point of the text's start, rotation in degrees)
STREETS = [
    ("Melrose", (16, 20.55), 0),
]

# LA River (drawn as a water band) and freeways (light gray dotted), grid points.
# The river and the 5 come from the northwest, cross Fletcher between Riverside and San Fernando, and stop where
# they bend south; the 5 runs on the river's south side. The 2 (Glendale Fwy) starts at Riverside / Allesandro and
# heads northeast over the 5 and the river. The 101 runs southeast between Bellevue and Temple, alongside the 10;
# west of Hoover it runs level, crosses Vermont between Melrose and Beverly, then angles northwest.
RIVER = [(53.5, 1.5), (58, 6), (66, 14)]
FREEWAYS = [
    # name, grid points, per-segment offset in units of D (None = on the points), label grid point
    ("101", [(15, 14), (24, 23), (38.5, 23), (61, 45.5)], None, (33, 23)),
    ("5",   RIVER, [-2, -2], (62.21, 11.39)),
    ("2",   [(56, 20), (69.5, 6.5)], None, (67.6, 8.4)),
]

# Silver Lake and Ivanhoe reservoirs, between the Sunset / Silver Lake and Silver Lake / Glendale stations
WATER = [
    [(47.1, 13.9), (48.2, 14.2), (48.7, 15.2), (48.3, 16.0), (47.4, 15.5)],  # Ivanhoe (northeast of Silver Lake on this map)
    # Echo Park Lake: east of Glendale, north of Bellevue, southwest of Sunset
    [(52.7, 32.0), (53.6, 31.7), (54.8, 32.9), (55.9, 34.0), (56.2, 35.0), (55.0, 35.4), (53.4, 35.3), (52.7, 34.2)],
    [(45.7, 15.6), (47.0, 16.4), (47.2, 18.0), (46.4, 19.5), (45.0, 19.8), (44.4, 18.6), (44.7, 16.9)],
]


def px(p):
    return (p[0] * G, p[1] * G)


def offset_polyline(pts, offs):
    pts = [px(p) for p in pts]
    if not offs:
        return pts
    segs = []
    for (a, b), o in zip(zip(pts, pts[1:]), offs):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        nx, ny = dy / L * o * D, -dx / L * o * D
        segs.append(((a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny)))
    out = [segs[0][0]]
    for s1, s2 in zip(segs, segs[1:]):
        out.append(intersect_lines(s1, s2) or ((s1[1][0] + s2[0][0]) / 2, (s1[1][1] + s2[0][1]) / 2))
    out.append(segs[-1][1])
    return out


def intersect_lines(s1, s2):
    (x1, y1), (x2, y2) = s1
    (x3, y3), (x4, y4) = s2
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-9:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


def closest(poly, q):
    best = None
    for a, b in zip(poly, poly[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = max(0, min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        p = (a[0] + t * dx, a[1] + t * dy)
        d = math.hypot(p[0] - q[0], p[1] - q[1])
        if best is None or d < best[0]:
            best = (d, p, (a, b))
    return best


def path_d(pts):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)


def label(name, x, y, side, r):
    """side is a compass point, or (grid x, grid y, text-anchor) to place the label exactly; \n starts a new line."""
    if isinstance(side, tuple):
        lx, ly = px(side[:2])
        lines = name.split("\n")
        spans = "".join(f'<tspan x="{lx:.1f}" dy="{0 if i == 0 else 14}">{t}</tspan>' for i, t in enumerate(lines))
        return f'<text class="lbl" x="{lx:.1f}" y="{ly:.1f}" text-anchor="{side[2]}">{spans}</text>'
    gap = r + 6
    dx, dy, anchor = {
        "n": (0, -gap - 2, "middle"), "s": (0, gap + 11, "middle"), "e": (gap, 4, "start"), "w": (-gap, 4, "end"),
        "ne": (gap * .7, -gap * .7 - 2, "start"), "nw": (-gap * .7, -gap * .7 - 2, "end"),
        "se": (gap * .7, gap * .7 + 9, "start"), "sw": (-gap * .7, gap * .7 + 9, "end"),
    }[side]
    return f'<text class="lbl" x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{name}</text>'


def badge(route, x, y):
    color, text = LINES[route][0], LINES[route][1]
    w = 14 + 8 * len(text)
    return (f'<g><rect x="{x - w / 2:.1f}" y="{y - 11:.1f}" width="{w}" height="22" rx="11" fill="{color}"/>'
            f'<text class="badge" x="{x:.1f}" y="{y + 4.5:.1f}" text-anchor="middle">{text}</text></g>')


BADGE_GAP = {("92", 1): 56, ("D", 0): 56}   # 92 ends beside the 10 and D beside the B; push their badges past


def end_badge(route, poly, end):
    a, b = (poly[0], poly[1]) if end == 0 else (poly[-1], poly[-2])
    dx, dy = a[0] - b[0], a[1] - b[1]
    L = math.hypot(dx, dy)
    g = BADGE_GAP.get((route, end), 22)
    return badge(route, a[0] + dx / L * g, a[1] + dy / L * g)


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        sys.exit("usage: build_metro.py VERSION   (writes site/metro/silver-lake-metro-VERSION.svg/.png)")
    svg = OUT_DIR / f"silver-lake-metro-{sys.argv[1]}.svg"
    png = svg.with_suffix(".png")
    for f in (svg, png):
        if f.exists():
            sys.exit(f"{f} exists; pick a new version number")
    polys = {r: offset_polyline(v[3], v[4]) for r, v in LINES.items()}
    width, height = 71 * G, 52 * G
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'font-family="Helvetica Neue, Arial, sans-serif">',
           "<title>Silver Lake transit, metro-style map</title>",
           "<style>.lbl{font-size:12.5px;font-weight:700;fill:#111;paint-order:stroke;stroke:#fff;stroke-width:4px;"
           "stroke-linejoin:round}.badge{font-size:12px;font-weight:700;fill:#fff}.leg{font-size:13px;fill:#222}"
           ".fwy{font-size:10.5px;font-weight:700;fill:#888}.street{font-size:12px;font-style:italic;fill:#666}.water{font-size:12px;font-style:italic;font-weight:600;fill:#2f6fa3;paint-order:stroke;stroke:#d8ecfa;"
           "stroke-width:3px}.title{font-size:22px;font-weight:700;fill:#111}.note{font-size:12px;fill:#666}</style>",
           f'<rect width="{width}" height="{height}" fill="#fff"/>']

    # water
    for i, poly in enumerate(WATER):
        pts = [px(p) for p in poly]
        # smooth closed shape through the points (Catmull-Rom to cubic Bezier)
        n, d = len(pts), ""
        for k in range(n):
            p0, p1, p2, p3 = pts[k - 1], pts[k], pts[(k + 1) % n], pts[(k + 2) % n]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
            c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
            d += (f"M{p1[0]:.1f},{p1[1]:.1f}" if k == 0 else "") + \
                f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
        out.append(f'<path d="{d}Z" fill="#a9d4f5" stroke="#6fb0e3" stroke-width="1.5"/>')
    river = path_d([px(p) for p in RIVER])
    out.append(f'<path d="{river}" fill="none" stroke="#6fb0e3" stroke-width="10" stroke-linejoin="round" '
               f'stroke-linecap="round"/><path d="{river}" fill="none" stroke="#a9d4f5" stroke-width="7" '
               f'stroke-linejoin="round" stroke-linecap="round"/>')
    x, y = px((59.6, 7.6))
    out.append(f'<text class="water" x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-size="10" dy="3.5" '
               f'transform="rotate(45 {x:.1f} {y:.1f})">LA River</text>')

    # freeways
    for name, pts, offs, lab in FREEWAYS:
        out.append(f'<path d="{path_d(offset_polyline(pts, offs))}" fill="none" stroke="#b9b9b9" stroke-width="3" '
                   f'stroke-dasharray="0.1 6" stroke-linecap="round" stroke-linejoin="round"/>')
    for name, pts, offs, lab in FREEWAYS:
        x, y = px(lab)
        w = 10 + 7 * len(name)
        out.append(f'<rect x="{x - w / 2:.1f}" y="{y - 8:.1f}" width="{w}" height="16" rx="4" fill="#fff" '
                   f'stroke="#b9b9b9" stroke-width="1.5"/><text class="fwy" x="{x:.1f}" y="{y + 3.8:.1f}" '
                   f'text-anchor="middle">{name}</text>')

    cx, cy = px((45.85, 17.9))
    out.append(f'<text class="water" x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-size="10">Silver Lake</text>')
    cx, cy = px((54.4, 34.4))
    out.append(f'<text class="water" x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-size="11">Echo Park</text>')

    for text, gp, rot in STREETS:
        x, y = px(gp)
        out.append(f'<text class="street" x="{x:.1f}" y="{y:.1f}" transform="rotate({rot} {x:.1f} {y:.1f})">{text}</text>')

    # lines, each with a white casing so crossings read clearly
    for r in DRAW:
        d = path_d(polys[r])
        out.append(f'<path d="{d}" fill="none" stroke="#fff" stroke-width="{W + 4}" stroke-linejoin="round"/>')
        out.append(f'<path d="{d}" fill="none" stroke="{LINES[r][0]}" stroke-width="{W}" stroke-linecap="round" '
                   f'stroke-linejoin="round"/>')
    for r in DRAW:
        if r != "182":   # 182's west end is Vermont / Sunset
            out.append(end_badge(r, polys[r], 0))
        out.append(end_badge(r, polys[r], 1))

    # stations
    for name, kind, gp, lines, side in STATIONS:
        q = px(gp)
        if kind == "rail":
            x, y = closest(polys["B"], q)[1]
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="#fff" stroke="#111" stroke-width="3.5"/>'
                       f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#fff" stroke="#111" stroke-width="2.5"/>')
            out.append(label(name, x, y, side, 11))
        elif kind == "stop":
            x, y = closest(polys[lines[0]], q)[1]
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#fff" stroke="#111" stroke-width="2.5"/>')
            out.append(label(name, x, y, side, 5))
        elif kind == "cross":
            s1, s2 = closest(polys[lines[0]], q)[2], closest(polys[lines[1]], q)[2]
            x, y = intersect_lines(s1, s2)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="#fff" stroke="#111" stroke-width="3"/>')
            out.append(label(name, x, y, side, 7))
        else:  # xfer: capsule across parallel lines
            ps = [closest(polys[r], q)[1] for r in lines]
            ps.sort(key=lambda p: (p[0], p[1]))
            a, b = ps[0], ps[-1]
            out.append(f'<path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" stroke="#111" stroke-width="16" '
                       f'stroke-linecap="round"/><path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" '
                       f'stroke="#fff" stroke-width="10" stroke-linecap="round"/>')
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            out.append(label(name, mx, my, side, 8 + math.hypot(b[0] - a[0], b[1] - a[1]) / 2))

    # title and legend, bottom left
    lx, ly = 3 * G, 37.6 * G
    out.append(f'<text class="title" x="{lx}" y="{ly}">Silver Lake transit</text>')
    out.append(f'<text class="note" x="{lx}" y="{ly + 20}">Simplified diagram, not to scale. LA Metro schedule data.</text>')
    for i, r in enumerate(ORDER):
        y = ly + 48 + i * 26
        out.append(f'<line x1="{lx}" y1="{y}" x2="{lx + 34}" y2="{y}" stroke="{LINES[r][0]}" stroke-width="{W}" '
                   f'stroke-linecap="round"/>')
        out.append(f'<text class="leg" x="{lx + 46}" y="{y + 4.5}">{LINES[r][2]}</text>')
    y = ly + 48 + len(ORDER) * 26
    out.append(f'<rect x="{lx}" y="{y - 7}" width="34" height="14" rx="7" fill="#a9d4f5" stroke="#6fb0e3"/>'
               f'<text class="leg" x="{lx + 46}" y="{y + 4.5}">Silver Lake, Ivanhoe and Echo Park lakes; LA River</text>')
    y += 26
    out.append(f'<line x1="{lx}" y1="{y}" x2="{lx + 34}" y2="{y}" stroke="#b9b9b9" stroke-width="3" '
               f'stroke-dasharray="0.1 6" stroke-linecap="round"/><text class="leg" x="{lx + 46}" y="{y + 4.5}">'
               f'Freeways: 101, 5, 2</text>')
    y += 30
    out.append(f'<circle cx="{lx + 17}" cy="{y}" r="9" fill="#fff" stroke="#111" stroke-width="3"/>'
               f'<circle cx="{lx + 17}" cy="{y}" r="3.5" fill="#fff" stroke="#111" stroke-width="2"/>'
               f'<text class="leg" x="{lx + 46}" y="{y + 4.5}">Metro Rail station</text>')

    out.append("</svg>")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg.write_text("\n".join(out) + "\n")
    print(f"wrote {svg}")
    subprocess.run([CHROME, "--headless=old", "--no-sandbox", "--hide-scrollbars", f"--window-size={width},{height}",
                    f"--screenshot={png}", svg.as_uri()], check=True, capture_output=True)
    print(f"wrote {png}")


if __name__ == "__main__":
    main()
