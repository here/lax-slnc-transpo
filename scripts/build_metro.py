"""Draw a simplified, metro-style (schematic) map of transit through Silver Lake.

Writes site/metro/silver-lake-metro-N.svg and .png, where N is the version given on the command line
(python3 scripts/build_metro.py 3). It refuses to overwrite an existing version: earlier versions are kept as
published, and this file always describes the latest one (see git history for the layout of earlier ones).

A series name gives a separately numbered variant from the same layout: python3 scripts/build_metro.py --series
mobile 1 writes silver-lake-metro-mobile-1.svg/.png using PROFILES["mobile"] (a tighter crop, larger text, no
built-in legend, 2x pixels). Add a profile under another descriptor to start another series.

--series print N writes silver-lake-transit-N-DATE.svg and a Letter-landscape .pdf (vector, via Chromium's
print-to-PDF), where N is the main-series map version it is based on and DATE is PROFILES["print"]["date"]: the
full map with a larger legend and a footer (which shows DATE) in the empty lower-right corner (no extra height). Hand-laid on a 24px grid with only horizontal, vertical and 45-degree
segments; it is a diagram, not to scale. Routes follow site/transit/data/transit.json (LA Metro GTFS):
B Line on Vermont; 2 on Sunset then Alvarado; 4 on Santa Monica then Sunset; 10 on Melrose, Hoover and Temple;
92 on Glendale Blvd; 93 on Alvarado, Glendale, Riverside and Fletcher; 182 on Fountain, Hyperion, Rowena and
Fletcher to York (its Los Feliz loop is left off). 93 and 182 share Fletcher from Riverside to San Fernando Rd. 92 leaves Glendale at Bellevue, runs southeast below Echo Park Lake and down Edgeware to Temple, then runs with the 10. 93 starts at
Westlake / MacArthur Park. Silver Lake and Ivanhoe reservoirs and Echo Park Lake are drawn as small water shapes.

The PNG is rendered with Playwright's headless Chromium (CHROME overrides the path); old headless mode is
used because the new one subtracts window chrome from --window-size and clips the bottom.
"""
import argparse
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

# crop: (x0, y0, x1, y1) in grid units, or None for the whole map; text: multiplier for every text size and label
# offset; legend: draw the title and legend in the image; dpr: device pixel ratio of the PNG
# label placements for the full map at 1.4x text (main series from version 15, and the print series)
FULL_SIDES = {"Sunset / Coronado": "w", "Eagle Rock / York": (67.5, 3.3, "end"),
              "Sunset / Alvarado": (47.9, 26.35, "end"),
              "Temple / Coronado": (43.2, 28.2, "start"),
              "Alvarado / Beverly": (43.0, 31.9, "end"),
              "Westlake / MacArthur Park": (35.8, 39.25, "end"),
              "Riverside /\nFletcher": (56.45, 9.35, "start")}
FULL_NAMES = {"Sunset / Alvarado": "Sunset /\nAlvarado",
              "Temple / Coronado": "Temple /\nCoronado",
              "Alvarado / Beverly": "Alvarado /\nBeverly"}

PROFILES = {
    # full map; from version 15 the text is 1.4x (the most this layout takes without labels on lines), with a few labels split or moved to fit the larger text
    "":       dict(crop=None, text=1.4, legend=True, dpr=1, sides=FULL_SIDES, names=FULL_NAMES),
    # Letter landscape PDF (color): same map, legend at 1.6x with tighter rows (legend_row), and a footer set in the
    # lower-right corner inside the existing canvas
    "print":  dict(crop=None, text=1.4, legend=True, legend_text=1.6, legend_row=24, dpr=1, sides=FULL_SIDES,
                   names=FULL_NAMES, pdf=True, date="2026-12-16", stem="silver-lake-transit-{version}-{date}",
                   footer="made with \u2600\ufe0f from herebox.org on {date}"),
    # phone test: Vermont to Echo Park, Hollywood Blvd to Westlake; legend left to the page around the image
    "mobile": dict(crop=(22.5, 4, 58.5, 41), text=1.5, legend=False, dpr=2),
    # tall phone crop, roughly Hoover to Riverside and Rowena to Westlake. Lines leaving the frame get a route badge
    # just inside the edge (edge_badges); hide drops minor stops; sides overrides label placement for this crop.
    "mobile-tall": dict(
        crop=(33.5, 3.5, 61, 43.5), text=1.5, legend=False, dpr=2, edge_badges=True,
        fwy_labels={"101": (50, 34.5)},
        hide={"Hoover / Clinton", "Fletcher / Glendale", "Sunset / Hollywood", "San Fernando / Fletcher",
              "Sunset / Echo Park"},
        sides={"Temple / Coronado": (42.75, 28.6, "start"),
               "Westlake / MacArthur Park": (38.6, 39.25, "start"),
               "Riverside / Allesandro": (56.6, 20.9, "start")},
        names={"Westlake / MacArthur Park": "Westlake /\nMacArthur Park",
               "Riverside / Allesandro": "Riverside /\nAllesandro"},
    ),
}
T = 1.0   # text scale of the profile being drawn; set in main()

# route: (color, label, legend name, grid points, per-segment offset in units of D; + is left of travel)
LINES = {
    "B":   ("#e8382b", "B",   "B Line (subway)",                [(6, 6), (24, 6), (26, 8), (26, 34), (32, 34), (37, 39), (47, 49)], None),
    "2":   ("#ee9638", "2",   "Bus 2 · Sunset / Alvarado",      [(13, 11), (33, 11), (49, 27), (45, 31), (35, 41)], None),
    "4":   ("#3a8a2e", "4",   "Bus 4 · Santa Monica / Sunset",  [(9, 16), (38, 16), (49, 27), (62, 40)], [0, 1, 1]),
    "10":  ("#8e9196", "10",  "Bus 10 · Melrose / Temple",      [(11, 21), (35, 21), (58, 44)], None),
    "93":  ("#3d8ef0", "93",  "Bus 93 · Alvarado / Glendale",   [(37, 40), (37, 33), (46, 24), (49, 27), (56, 20), (56, 8), (60, 4), (62, 2)], [0, 0, 2, 0, 0, 1, 1]),
    "92":  ("#d6338a", "92",  "Bus 92 · Glendale Blvd",         [(52, 2), (52, 35), (55, 38), (55, 41), (58, 44)], [0, 0, 0, 1]),
    # D Line shares the B Line from downtown to Wilshire / Vermont, on its south side, then runs west on Wilshire
    "D":   ("#a05da5", "D",   "D Line (subway)",                [(47, 49), (37, 39), (32, 34), (12, 34)], [1, 1, 1]),
    # 14 on Beverly: below Melrose, through Vermont / Beverly, then southeast two grid units below the 10 (Temple),
    # crossing the 93 at Rampart and the 2 at Alvarado south of Temple
    "14":  ("#1b9e9e", "14",  "Bus 14 · Beverly Blvd",          [(11, 26), (38, 26), (48, 36)], None),
    "182": ("#9a6b3c", "182", "Bus 182 · Fountain / Rowena / Fletcher", [(26, 11), (37, 11), (40, 8), (56, 8), (60, 4), (68, 4)], [-1, 0, 0, 0, 0]),
}
ORDER = ["B", "D", "2", "4", "10", "14", "92", "93", "182"]
DRAW = ["10", "14", "92", "182", "93", "4", "2", "D", "B"]   # bottom to top

# (name, kind, grid point, lines, label side) -- kind: rail = B Line station; stop = one line;
# xfer = parallel lines, drawn as a capsule across them; cross = two lines crossing
STATIONS = [
    ("Vermont / Sunset",         "rail",  (26, 11), ["B"],        "nw"),
    ("Vermont / Santa Monica",   "rail",  (26, 16), ["B"],        "nw"),
    ("Vermont / Beverly",        "rail",  (26, 26), ["B"],        "nw"),
    ("Wilshire / Vermont",       "rail",  (26, 34), ["B"],        "nw"),
    ("Westlake / MacArthur Park", "rail", (37, 39), ["B"],        "w"),
    ("Sunset / Hollywood",       "stop",  (33, 11), ["2"],        "n"),
    ("Sunset / Santa Monica",    "xfer",  (38, 16), ["2", "4"],   "ne"),
    ("Sunset / Silver Lake",     "xfer",  (43.5, 21.5), ["2", "4"], "w"),
    ("Sunset / Coronado",        "xfer",  (46, 24), ["2", "4", "93"], "sw"),
    ("Sunset / Alvarado",        "xfer",  (49, 27), ["2", "4", "93"], "w"),
    ("Sunset / Glendale",        "cross", (52, 30), ["4", "92"],  "e"),
    ("Sunset / Echo Park",       "stop",  (58, 36), ["4"],        "ne"),
    ("Temple / Coronado",        "cross", (42, 28), ["10", "93"], "e"),
    ("Rampart / Beverly",        "cross", (41, 29), ["14", "93"], "w"),
    ("Alvarado / Beverly",       "cross", (44, 32), ["14", "2"],  "w"),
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
    ("Hollywood Blvd", (12, 5.55), 0),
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
        spans = "".join(f'<tspan x="{lx:.1f}" dy="{0 if i == 0 else 14 * T:.1f}">{t}</tspan>' for i, t in enumerate(lines))
        return f'<text class="lbl" x="{lx:.1f}" y="{ly:.1f}" text-anchor="{side[2]}">{spans}</text>'
    gap = r + 6
    dx, dy, anchor = {
        "n": (0, -gap - 2 * T, "middle"), "s": (0, gap + 11 * T, "middle"), "e": (gap, 4 * T, "start"),
        "w": (-gap, 4 * T, "end"), "ne": (gap * .7, -gap * .7 - 2 * T, "start"),
        "nw": (-gap * .7, -gap * .7 - 2 * T, "end"), "se": (gap * .7, gap * .7 + 9 * T, "start"),
        "sw": (-gap * .7, gap * .7 + 9 * T, "end"),
    }[side]
    return f'<text class="lbl" x="{x + dx:.1f}" y="{y + dy:.1f}" text-anchor="{anchor}">{name}</text>'


def badge(route, x, y):
    color, text = LINES[route][0], LINES[route][1]
    w, h = (14 + 8 * len(text)) * T, 22 * T
    return (f'<g><rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h / 2:.1f}" '
            f'fill="{color}"/><text class="badge" x="{x:.1f}" y="{y + 4.5 * T:.1f}" text-anchor="middle">{text}</text></g>')


BADGE_GAP = {("92", 1): 56, ("D", 0): 56}   # 92 ends beside the 10 and D beside the B; push their badges past


def end_badge(route, poly, end, with_pos=False):
    a, b = (poly[0], poly[1]) if end == 0 else (poly[-1], poly[-2])
    dx, dy = a[0] - b[0], a[1] - b[1]
    L = math.hypot(dx, dy)
    g = BADGE_GAP.get((route, end), 22) * T
    pos = (a[0] + dx / L * g, a[1] + dy / L * g)
    return (badge(route, *pos), pos) if with_pos else badge(route, *pos)


def edge_crossings(poly, rect):
    """Points where a polyline leaves rect (x0, y0, x1, y1), each with a unit vector along that edge."""
    x0, y0, x1, y1 = rect
    edges = [((x0, y0), (x0, y1), (0, 1)), ((x1, y0), (x1, y1), (0, 1)),
             ((x0, y0), (x1, y0), (1, 0)), ((x0, y1), (x1, y1), (1, 0))]
    inside = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    hits = []
    for a, b in zip(poly, poly[1:]):
        if inside(a) == inside(b):
            continue
        for e0, e1, along in edges:
            p = intersect_lines((a, b), (e0, e1))
            if not p:
                continue
            on_seg = min(a[0], b[0]) - .01 <= p[0] <= max(a[0], b[0]) + .01 and \
                min(a[1], b[1]) - .01 <= p[1] <= max(a[1], b[1]) + .01
            if on_seg and inside(p):
                hits.append((p, along))
                break
    return hits


LT = 1.0     # legend text scale of the profile being drawn
LROW = 26    # legend row spacing at scale 1, px


def main():
    global T, LT, LROW
    ap = argparse.ArgumentParser(description="Write site/metro/silver-lake-metro[-SERIES]-VERSION.svg/.png")
    ap.add_argument("--series", default="", choices=list(PROFILES), help="variant series, e.g. mobile")
    ap.add_argument("--text", type=float, help="override the profile's text scale (for trying sizes)")
    ap.add_argument("version", type=int, help="version number (for print: the main map version it is based on)")
    args = ap.parse_args()
    prof = PROFILES[args.series]
    T = args.text or prof["text"]
    LT = prof.get("legend_text", T)
    LROW = prof.get("legend_row", 26)
    stem = "silver-lake-metro" + (f"-{args.series}" if args.series else "") + f"-{args.version}"
    if prof.get("stem"):   # e.g. print: named for the main map version it is based on, and its date
        stem = prof["stem"].format(version=args.version, date=prof.get("date", ""))
    svg = OUT_DIR / f"{stem}.svg"
    png = svg.with_suffix(".pdf" if prof.get("pdf") else ".png")
    for f in (svg, png):
        if f.exists():
            sys.exit(f"{f} exists; pick a new version number")
    polys = {r: offset_polyline(v[3], v[4]) for r, v in LINES.items()}
    x0, y0, x1, y1 = prof["crop"] or (0, 0, 71, max(52, math.ceil((legend_top() + legend_h() + 10) / G)))
    vx, vy, width, height = x0 * G, y0 * G, (x1 - x0) * G, (y1 - y0) * G
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx} {vy} {width} {height}" width="{width}" '
           f'height="{height}" font-family="Helvetica Neue, Arial, sans-serif">',
           "<title>Silver Lake transit, metro-style map</title>",
           f"<style>.lbl{{font-size:{12.5 * T}px;font-weight:700;fill:#111;paint-order:stroke;stroke:#fff;"
           f"stroke-width:{4 * T}px;stroke-linejoin:round}}.badge{{font-size:{12 * T}px;font-weight:700;fill:#fff}}"
           f".leg{{font-size:{13 * LT}px;fill:#222}}"
           f".fwy{{font-size:{10.5 * T}px;font-weight:700;fill:#888}}.street{{font-size:{12 * T}px;font-style:italic;"
           f"fill:#666}}.water{{font-size:{12 * T}px;font-style:italic;font-weight:600;fill:#2f6fa3;paint-order:stroke;stroke:#d8ecfa;"
           f"stroke-width:3px}}.title{{font-size:{22 * LT}px;font-weight:700;fill:#111}}.note{{font-size:{12 * LT}px;fill:#666}}"
           f".foot{{font-size:{12 * T}px;fill:#666}}</style>",
           f'<rect x="{vx}" y="{vy}" width="{width}" height="{height}" fill="#fff"/>']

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
    out.append(f'<text class="water" x="{x:.1f}" y="{y:.1f}" text-anchor="middle" font-size="{10 * T}" dy="{3.5 * T}" '
               f'transform="rotate(45 {x:.1f} {y:.1f})">LA River</text>')

    # freeways
    for name, pts, offs, lab in FREEWAYS:
        out.append(f'<path d="{path_d(offset_polyline(pts, offs))}" fill="none" stroke="#b9b9b9" stroke-width="3" '
                   f'stroke-dasharray="0.1 6" stroke-linecap="round" stroke-linejoin="round"/>')
    for name, pts, offs, lab in FREEWAYS:
        x, y = px(prof.get("fwy_labels", {}).get(name, lab))
        if not (vx + G <= x <= vx + width - G and vy + G <= y <= vy + height - G):
            continue   # would be cut off by this profile's frame
        w, h = (10 + 7 * len(name)) * T, 16 * T
        out.append(f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="4" fill="#fff" '
                   f'stroke="#b9b9b9" stroke-width="1.5"/><text class="fwy" x="{x:.1f}" y="{y + 3.8 * T:.1f}" '
                   f'text-anchor="middle">{name}</text>')

    cx, cy = px((45.85, 17.9))
    out.append(f'<text class="water" x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-size="{10 * T}">Silver Lake</text>')
    cx, cy = px((54.4, 34.4))
    out.append(f'<text class="water" x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" font-size="{11 * T}">Echo Park</text>')

    for text, gp, rot in STREETS:
        x, y = px(gp)
        out.append(f'<text class="street" x="{x:.1f}" y="{y:.1f}" transform="rotate({rot} {x:.1f} {y:.1f})">{text}</text>')

    # lines, each with a white casing so crossings read clearly
    for r in DRAW:
        d = path_d(polys[r])
        out.append(f'<path d="{d}" fill="none" stroke="#fff" stroke-width="{W + 4}" stroke-linejoin="round"/>')
        out.append(f'<path d="{d}" fill="none" stroke="{LINES[r][0]}" stroke-width="{W}" stroke-linecap="round" '
                   f'stroke-linejoin="round"/>')
    inset = (vx + 0.75 * G, vy + 0.75 * G, vx + width - 0.75 * G, vy + height - 0.75 * G)
    inside = lambda p: inset[0] <= p[0] <= inset[2] and inset[1] <= p[1] <= inset[3]
    placed = []
    for r in DRAW:
        for end in (0, 1):
            if r == "182" and end == 0:   # 182's west end is Vermont / Sunset
                continue
            svg_badge, pos = end_badge(r, polys[r], end, with_pos=True)
            tip = polys[r][0 if end == 0 else -1]
            if not inside(pos) and inside(tip):   # line ends in frame but its badge would not: pull the badge in
                pos = (min(max(pos[0], inset[0]), inset[2]), min(max(pos[1], inset[1]), inset[3]))
                svg_badge = badge(r, *pos)
            if inside(pos):
                out.append(svg_badge)
                placed.append(pos)
    if prof.get("edge_badges"):
        for r in DRAW:
            for pos, along in edge_crossings(polys[r], inset):
                # nudge along the edge, alternating sides, until clear of badges already placed and inside the frame
                clear = lambda q: inside(q) and all(math.hypot(q[0] - p[0], q[1] - p[1]) > 26 * T for p in placed)
                for k in (0, 1, -1, 2, -2, 3, -3):
                    q = (pos[0] + along[0] * 26 * T * k, pos[1] + along[1] * 26 * T * k)
                    if clear(q):
                        pos = q
                        break
                placed.append(pos)
                out.append(badge(r, *pos))

    # stations
    for name, kind, gp, lines, side in STATIONS:
        if name in prof.get("hide", ()):
            continue
        if not (vx <= px(gp)[0] <= vx + width and vy <= px(gp)[1] <= vy + height):
            continue   # outside this profile's frame; its label would poke in from the edge
        side = prof.get("sides", {}).get(name, side)
        name = prof.get("names", {}).get(name, name)
        if "\n" in name and not isinstance(side, tuple):
            name = name.replace("\n", " ")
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
    if prof["legend"]:
        legend(out)
    if prof.get("footer"):   # lower-right corner, inside the canvas
        out.append(f'<text class="foot" x="{vx + width - 0.75 * G:.1f}" y="{vy + height - 0.6 * G:.1f}" '
                   f'text-anchor="end">{prof["footer"].format(date=prof.get("date", ""))}</text>')
    if prof.get("pdf"):
        finish_pdf(out, svg, png, width, height)
    else:
        finish(out, svg, png, width, height, prof["dpr"])


LEGEND_TOP = 36.4 * G   # baseline of the legend title at text scale 1


def legend_top():
    return LEGEND_TOP + (LT - 1) * 20


def legend_h():
    """Legend height below the title baseline, px (347 at scale 1 with 26px rows)."""
    return (48 + len(ORDER) * LROW + LROW + 30 + 9) * LT


def legend(out):
    T, row = LT, LROW   # legend drawn at its own scale
    lx, ly = 3 * G, legend_top()
    out.append(f'<text class="title" x="{lx}" y="{ly}">Silver Lake transit</text>')
    out.append(f'<text class="note" x="{lx}" y="{ly + 20 * T:.1f}">Simplified diagram, not to scale. LA Metro schedule data.</text>')
    for i, r in enumerate(ORDER):
        y = ly + (48 + i * row) * T
        out.append(f'<line x1="{lx}" y1="{y:.1f}" x2="{lx + 34 * T:.1f}" y2="{y:.1f}" stroke="{LINES[r][0]}" stroke-width="{W}" '
                   f'stroke-linecap="round"/>')
        out.append(f'<text class="leg" x="{lx + 46 * T:.1f}" y="{y + 4.5 * T:.1f}">{LINES[r][2]}</text>')
    y = ly + (48 + len(ORDER) * row) * T
    out.append(f'<rect x="{lx}" y="{y - 7 * T:.1f}" width="{34 * T:.1f}" height="{14 * T:.1f}" rx="{7 * T:.1f}" fill="#a9d4f5" stroke="#6fb0e3"/>'
               f'<text class="leg" x="{lx + 46 * T:.1f}" y="{y + 4.5 * T:.1f}">Silver Lake, Ivanhoe and Echo Park lakes; LA River</text>')
    y += row * T
    out.append(f'<line x1="{lx}" y1="{y:.1f}" x2="{lx + 34 * T:.1f}" y2="{y:.1f}" stroke="#b9b9b9" stroke-width="3" '
               f'stroke-dasharray="0.1 6" stroke-linecap="round"/><text class="leg" x="{lx + 46 * T:.1f}" y="{y + 4.5 * T:.1f}">'
               f'Freeways: 101, 5, 2</text>')
    y += 30 * T
    out.append(f'<circle cx="{lx + 17 * T:.1f}" cy="{y:.1f}" r="{9 * T:.1f}" fill="#fff" stroke="#111" stroke-width="3"/>'
               f'<circle cx="{lx + 17 * T:.1f}" cy="{y:.1f}" r="{3.5 * T:.1f}" fill="#fff" stroke="#111" stroke-width="2"/>'
               f'<text class="leg" x="{lx + 46 * T:.1f}" y="{y + 4.5 * T:.1f}">Metro Rail station</text>')



def finish(out, svg, png, width, height, dpr):
    out.append("</svg>")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg.write_text("\n".join(out) + "\n")
    print(f"wrote {svg}")
    subprocess.run([CHROME, "--headless=old", "--no-sandbox", "--hide-scrollbars", f"--window-size={round(width)},{round(height)}",
                    f"--force-device-scale-factor={dpr}", f"--screenshot={png}", svg.as_uri()],
                   check=True, capture_output=True)
    print(f"wrote {png}")


def finish_pdf(out, svg, pdf, width, height):
    """Write the SVG, then a one-page US Letter landscape PDF with the map scaled to fit inside 0.35in margins."""
    out.append("</svg>")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    svg.write_text("\n".join(out) + "\n")
    print(f"wrote {svg}")
    page = svg.with_suffix(".print.html")
    page.write_text(
        "<!doctype html><meta charset=utf-8><style>@page{size:11in 8.5in;margin:0.35in}"
        "html,body{margin:0}svg{display:block}</style>"
        # the viewBox keeps the map's proportions; it is scaled to fit the printable area and centered
        + out[0].replace(f'width="{width}" height="{height}"', 'width="10.3in" height="7.8in"')
        + "\n" + "\n".join(out[1:]))
    try:
        subprocess.run([CHROME, "--headless=old", "--no-sandbox", "--no-pdf-header-footer",
                        "--print-to-pdf-no-header", f"--print-to-pdf={pdf}", page.as_uri()],
                       check=True, capture_output=True)
    finally:
        page.unlink()
    print(f"wrote {pdf}")


if __name__ == "__main__":
    main()
