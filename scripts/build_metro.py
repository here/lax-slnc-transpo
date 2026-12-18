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
import base64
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
FULL_SIDES = {"Sunset / Coronado": "w", "Sunset / Santa Monica": (38.9, 15.0, "start"), "Sunset / Echo Park": (56.6, 32.6, "start"), "Lincoln / Cypress": (69.2, 12.1, "middle"),
              "Highland Park": (73.8, 14.4, "start"), "Montecito Heights": (73.7, 17.75, "start"),
              "Lincoln Heights": (73.7, 22.25, "start"),
              "San Fernando / Fletcher": (60.9, 3.6, "start"), "Riverside / Allesandro": (59.6, 14.9, "end"), "Hoover / Clinton": (34.5, 20.35, "start"), "Sunset / Silver Lake": (45.3, 21.45, "start"), "Eagle Rock / York": (67.2, 3.6, "start"),
              "Sunset / Alvarado": (47.9, 26.35, "end"),
              "Temple / Coronado": (43.2, 28.2, "start"),
              "Alvarado / Beverly": (43.0, 31.9, "end"),
              "Westlake / MacArthur Park": (35.8, 39.25, "end"),
              "Riverside /\nFletcher": (60.85, 9.8, "end")}
FULL_NAMES = {"Highland Park": "Highland\nPark", "Montecito Heights": "Montecito\nHeights",
              "Lincoln Heights": "Lincoln\nHeights",
              "Sunset / Alvarado": "Sunset /\nAlvarado", "Sunset / Santa Monica": "Sunset /\nSanta Monica", "Sunset / Echo Park": "Sunset /\nEcho Park", "Lincoln / Cypress": "Lincoln /\nCypress",
              "San Fernando / Fletcher": "San Fernando /\nFletcher", "Eagle Rock / York": "Eagle Rock /\nYork",
              "Riverside / Allesandro": "Riverside /\nAllesandro",
              "Sunset / Silver Lake": "Sunset /\nSilver Lake",
              "Temple / Coronado": "Temple /\nCoronado",
              "Alvarado / Beverly": "Alvarado /\nBeverly"}

# full map frame from version 18: the layout is shifted left (shift, grid units) after the lines west of Vermont were
# shortened; width is the canvas width in grid units. The legend is split: title and note top left; buses in a
# column at bottom left (below the B/D diagonal); then rail lines, and water / freeways / stations, in two short
# columns whose last rows line up with the last bus row. Points are canvas grid units (after the shift): the first
# bus row, and the left edge of each short column.
FULL_FRAME = dict(shift=-15.5, shift_y=1.5, width=65, badge_row=True,
                  # 182's west end is Vermont / Sunset: its badge sits just under the brown line, southeast of the station
                  badge_at={("182", 0): (30.8, 12.6), ("92", 0): (57, -0.5), ("93", 1): (59.3, -0.5), ("94", 0): (61.2, -0.5),
                            ("A", 1): (65.35, 25.8), ("94", 1): (67.1, 25.8)},   # v57: centered on the two line ends
                  legend_layout=dict(title=(1, 2.3), buses=(1, 44.5), rail=23, misc=35))
MAP_H = 49   # canvas height the map itself needs (grid units); the legend may need more

PROFILES = {
    # full map; from version 15 the text is 1.4x (the most this layout takes without labels on lines), with a few labels split or moved to fit the larger text
    "":       dict(crop=None, text=1.4, legend=True, dpr=1, sides=FULL_SIDES, names=FULL_NAMES, **FULL_FRAME,
                   date="2026-12-17", footer="v{version} on {date}\nmade with \u2600\ufe0f from herebox.org"),   # footer from v24; two centered lines from v46
    # Letter landscape PDF (color): same map, legend at 1.6x with tighter rows (legend_row), and a footer set in the
    # lower-right corner inside the existing canvas
    "print":  dict(crop=None, text=1.4, legend=True, legend_text=1.6, legend_row=24, dpr=1, sides=FULL_SIDES,
                   **dict(FULL_FRAME, legend_layout=dict(title=(1, 2.3), buses=(1, 44.5), rail=25, misc=38)),
                   names=FULL_NAMES, pdf=True, date="2026-12-17", stem="silver-lake-transit-{version}-{date}",
                   footer="v{version} on {date}\nmade with \u2600\ufe0f from herebox.org"),
    # phone test: Vermont to Echo Park, Hollywood Blvd to Westlake; legend left to the page around the image
    "mobile": dict(crop=(22.5, 4, 58.5, 41), text=1.5, legend=False, dpr=2),
    # tall phone crop, roughly Hoover to Riverside and Rowena to Westlake. Lines leaving the frame get a route badge
    # just inside the edge (edge_badges); hide drops minor stops; sides overrides label placement for this crop.
    "mobile-tall": dict(
        crop=(33.5, 3.5, 61, 43.5), text=1.5, legend=False, dpr=2, edge_badges=True,
        fwy_labels={"101": (50, 34.5)},
        hide={"Hoover / Clinton", "Fletcher / Glendale", "Sunset / Hollywood", "San Fernando / Fletcher",
              "Sunset / Echo Park", "Sunset / Douglas", "Dodger Stadium", "Union Station"},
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
    # from version 21 the 2 and 93 end in short vertical drops below Westlake / MacArthur Park; from version 22 the
    # end badges of the 2, 93, D, B, 10 and 92 sit in one row (BADGE_ROW), in that order
    "B":   ("#e8382b", "B",   "B Line (subway)",                [(19, 6), (26, 6), (28, 8), (28, 34), (32, 34), (37, 39), (41.5, 43.5)], None),
    "2":   ("#ee9638", "2",   "Bus 2 · Sunset / Alvarado",      [(19, 11), (33, 11), (49, 27), (45, 31), (35, 41), (35, 44)], None),
    "4":   ("#3a8a2e", "4",   "Bus 4 · Santa Monica / Sunset",  [(19, 16), (38, 16), (49, 27), (62, 40)], [0, 1, 1]),
    "10":  ("#8e9196", "10",  "Bus 10 · Melrose / Temple",      [(19, 21), (35, 21), (57.5, 43.5)], None),
    "93":  ("#455a64", "93",  "Bus 93 · Alvarado / Glendale",   [(37, 44), (37, 33), (46, 24), (49, 27), (52, 24), (61.25, 14.75), (56, 9.5), (60, 5.5), (60, 0.7)], [0, 0, 2, 0, 0, 0, 1, 1]),
    "92":  ("#d6338a", "92",  "Bus 92 · Glendale Blvd",         [(57, 0.7), (57, 1.5), (52, 6.5), (52, 35), (55, 38), (55, 41), (57.5, 43.5)], [0, 0, 0, 0, 0, 1]),
    # D Line shares the B Line from downtown to Wilshire / Vermont, on its south side, then runs west on Wilshire
    "D":   ("#a05da5", "D",   "D Line (subway)",                [(41.5, 43.5), (37, 39), (32, 34), (19, 34)], [1, 1, 1]),
    # 14 on Beverly: below Melrose, through Vermont / Beverly, then southeast two grid units below the 10 (Temple),
    # crossing the 93 at Rampart and the 2 at Alvarado south of Temple
    "14":  ("#1b9e9e", "14",  "Bus 14 · Beverly Blvd",          [(19, 26), (38, 26), (48, 36)], None),
    # 182 continues east past Eagle Rock / York, bends southeast to Highland Park, then south through Montecito Heights
    # and Lincoln Heights, then bends east
    "182": ("#9a6b3c", "182", "Bus 182 · Fountain / Rowena / Fletcher / York", [(28, 11), (37, 11), (38.5, 9.5), (56, 9.5), (60, 5.5), (69.5, 5.5), (73, 9), (73, 24), (74, 25), (77, 25)], [-1, 0, 0, 0, 0, 0, 0, 0, 0]),
    # A Line (light rail): transfer with the 182 at Highland Park; north then northeast toward Pasadena, and south
    # toward downtown; from version 29 one straight northeast run through Highland Park, crossing the 5 and the river,
    # with a single bend to south on the west side of the river
    "A":   ("#0072bc", "A",   "A Line (light rail)",            [(78, 8), (73, 13), (66, 20), (66, 24.5)], None),   # v55: ends level with the 296
    # 94 (from version 31): north of San Fernando / Fletcher it runs north beside the 93 (from version 32); southeast
    # across the A Line at Lincoln / Cypress, then (from version 33) alongside the A Line on its south/east side
    "94":  ("#c99700", "94",  "Bus 94 · San Fernando Rd",       [(60, 0.7), (60, 5.5), (70.25, 15.75), (66, 20), (66, 24.5)], [0, 0, 1, 1]),
    # 296 (drawn from version 50): from Lincoln / Cypress a short way northwest beside the 94, southwest across the
    # river and the 5, northwest to Riverside / Allesandro and on beside the 93 to Riverside / Fletcher, west beside
    # the 182 to Rowena / Glendale, north beside the 92 to Riverside / Glendale, then northwest to the Zoo
    # (version 51: indigo, and it continues south of Lincoln / Cypress between the river and the 5, past the 5's end)
    "296": ("#5e35b1", "296", "Bus 296 · Riverside / LA Zoo / Burbank",
            # from version 53: barely northwest of Lincoln / Cypress, southwest parallel to the A across the river (just
            # north of the river / 5 crossing) and the 5, then northwest straight into Riverside / Allesandro
            # version 56: after crossing the river it turns northwest between the river and the 5, then straight west
            [(71.2, 24.5), (71.2, 16.7), (70.25, 15.75), (69, 14.5), (67.15, 16.35), (65.55, 14.75), (61.25, 14.75),
             (56, 9.5), (52, 9.5), (52, 6.5), (48.5, 3)],
            [0, 1, 1, 0, 0, 0, 1, 1, 1, 1]),
}
ORDER = ["B", "D", "A", "2", "4", "10", "14", "92", "93", "94", "182", "296"]
# routes listed in the legend but not drawn on the map: (color, legend name); shown after the drawn buses (from v48)
LEGEND_ONLY = []   # the 296 was listed here in version 48-49
DRAW = ["10", "14", "92", "182", "296", "94", "93", "4", "2", "A", "D", "B"]   # bottom to top

# (name, kind, grid point, lines, label side) -- kind: rail = B Line station; stop = one line;
# xfer = parallel lines, drawn as a capsule across them; cross = two lines crossing
STATIONS = [
    ("Vermont / Sunset",         "rail",  (28, 11), ["B"],        "nw"),
    ("Vermont / Santa Monica",   "rail",  (28, 16), ["B"],        "nw"),
    ("Vermont / Beverly",        "rail",  (28, 26), ["B"],        "nw"),
    ("Wilshire / Vermont",       "rail",  (28, 34), ["B"],        "nw"),
    ("Westlake / MacArthur Park", "rail", (37, 39), ["B"],        "w"),
    ("Sunset / Hollywood",       "stop",  (33, 11), ["2"],        "n"),
    ("Sunset / Santa Monica",    "xfer",  (38, 16), ["2", "4"],   "ne"),
    ("Sunset / Silver Lake",     "xfer",  (43.5, 21.5), ["2", "4"], "w"),
    ("Sunset / Coronado",        "xfer",  (46, 24), ["2", "4", "93"], "sw"),
    ("Sunset / Alvarado",        "xfer",  (49, 27), ["2", "4", "93"], "w"),
    ("Sunset / Glendale",        "cross", (52, 30), ["4", "92"],  "e"),
    ("Sunset / Echo Park",       "stop",  (55.5, 33.5), ["4"],    "ne"),
    ("Sunset / Douglas",         "stop",  (58.5, 36.5), ["4"],    "e"),
    ("Temple / Coronado",        "cross", (42, 28), ["10", "93"], "e"),
    ("Rampart / Beverly",        "cross", (41, 29), ["14", "93"], "w"),
    ("Alvarado / Beverly",       "cross", (44, 32), ["14", "2"],  "w"),
    ("Temple / Alvarado",        "cross", (45, 31), ["10", "2"],  "e"),
    ("Temple / Glendale",        "stop",  (52, 38), ["10"],       "sw"),
    ("Temple / Edgeware",        "xfer",  (55.5, 41.5), ["10", "92"], "w"),
    ("Rowena / Hyperion",        "stop",  (40, 9.5), ["182"],      "n"),
    # from version 50 a short horizontal capsule covering where the 296 crosses the 92 and the 182
    ("Rowena / Glendale",        "xferh", (51.8, 9.71), ["296", "92"], "sw"),
    ("Riverside / Glendale",     "xferh", (51.7, 6.5), ["296", "92"], (51.0, 7.35, "end")),
    ("Zoo",                      "stop",  (49.5, 4.0), ["296"],     "sw"),
    ("Silver Lake / Glendale",   "stop",  (52, 13.5), ["92"],       "w"),
    ("Atwater",                  "stop",  (57, 1.1), ["92"],        "w"),
    ("San Fernando / Fletcher",  "xferh", (59.8, 5.35), ["93", "94"], "se"),   # horizontal capsule (version 33)
    ("Hoover / Clinton",         "stop",  (35, 21), ["10"],       "n"),
    ("Virgil / Melrose",         "stop",  (32, 21), ["10"],       "s"),
    ("Alvarado / Glendale",      "cross", (52, 24), ["92", "93"], "se"),
    ("Riverside / Allesandro",   "xfer",  (61.25, 14.75), ["93", "296"], "se"),   # near the 5, southeast of Riverside / Fletcher (v49)
    # label set in two lines between the 92 and the 93, leaving room east of the station for the river and the 5
    ("Riverside /\nFletcher",    "xfer",  (56.5, 9), ["182", "93"], (55.5, 10.95, "end")),
    ("Eagle Rock / York",        "stop",  (66, 5.5), ["182"],      "n"),
    ("Highland Park",            "rail",  (73, 13), ["A", "182"], "se"),
    ("Lincoln / Cypress",        "rail",  (70.25, 15.75), ["A", "94"], "n"),   # moved southeast in v54
    ("Montecito Heights",        "stop",  (73, 18), ["182"],      "e"),
    ("Lincoln Heights",          "stop",  (73, 22.5), ["182"],    "e"),
]

# street names set along a line: (text, grid point of the text's start, rotation in degrees)
# landmarks: (name, grid point of the marker, label side); drawn as a small black square with a label
# landmarks: (name, grid point of the marker's center, label side or None for no label, logo file in scripts/assets or
# None for a small black square, logo height in grid units). Logos are embedded in the SVG as data URIs.
#   union-station-la-clocktower-stack-black.svg: https://cdn.unionstationla.com/assets/svg/union-station-la-clocktower-stack-black.svg
#   los-angeles-dodgers-logo.svg: https://commons.wikimedia.org/wiki/File:Los_Angeles_Dodgers_Logo.svg
LANDMARKS = [
    ("Dodger Stadium", (63.2, 33.8), None, "los-angeles-dodgers-logo.svg", 4.0),   # northeast of Sunset / Douglas; no label from v42
    ("Union Station", (74.27, 44.4), None,   # v57: centered over the footer
      "union-station-la-clocktower-stack-black.svg", 9),   # lower right; the logo names it
    # (version 45 half size and gray, see GRAY_LANDMARKS; version 47 1.5x that)
]
ASSETS = Path(__file__).resolve().parent / "assets"
GRAY_LANDMARKS = {"Union Station"}   # logos drawn in mid gray instead of their own colors

STREETS = [
    ("Melrose", (19.4, 20.55), 0),
    ("Hollywood Blvd", (20, 5.55), 0),
]

# LA River (drawn as a water band) and freeways (light gray dotted), grid points.
# The river and the 5 come from the northwest, cross Fletcher between Riverside and San Fernando, and stop where
# they bend south (from version 16 they continue south, west of the A Line); the 5 runs on the river's south/west side.
# The 2 (Glendale Fwy) starts at Riverside / Allesandro, heads northeast over the 5 and the river, then bends north. The 101 runs southeast between Bellevue and Temple, alongside the 10;
# west of Hoover it runs level, crosses Vermont between Melrose and Beverly, then angles northwest.
# from version 52 the river bends south just after the 296 crosses it, so it crosses the 5 there, and the A and 94
# cross it further south (earlier: bent south past Montecito Heights from version 28)
RIVER = [(54, 2), (58, 6), (67.5, 15.5), (67.5, 23)]   # v55: down to the end of the 5   # version 53: bend moved east, close to Lincoln / Cypress
FREEWAYS = [
    # name, grid points, per-segment offset in units of D (None = on the points), label grid point
    ("101", [(21, 18), (26, 23), (38.5, 23), (59, 43.5)], None, (33, 23)),
    # the 5 follows the river's west side, then after Montecito Heights continues southeast across the river and turns
    # south again just west of the 182
    # version 56: further from the river (offset -4.1) so the 296 fits between them
    ("5",   [(54, 2), (58, 6), (69.6, 17.6), (69.6, 23)], [-4.1, -4.1, 0], (61.6, 12.0)),
    # the 2 starts at Alvarado / Glendale (from version 49) and runs northeast just north of the 93, crosses the 5 and
    # the river, then bends north between San Fernando / Fletcher and Eagle Rock / York
    ("2",   [(52, 23), (64, 11), (64, 0)], None, (64, 7.6)),
    # the 110 (from version 55) runs northeast parallel to the A; from version 56 on the A's north side
    ("110", [(67.9, 16.5), (77.2, 7.2)], None, (76.0, 8.4)),   # version 56: north side of the A
]

# Silver Lake and Ivanhoe reservoirs, between the Sunset / Silver Lake and Silver Lake / Glendale stations
WATER = [
    # Echo Park Lake: east of Glendale, north of Bellevue, southwest of Sunset (from version 38 traced from a map: narrow,
    # two lobes at the top; widened 1.6x so its name fits)
    [(52.78, 32.52), (53.25, 32.6), (53.78, 32.91), (54.27, 32.69), (54.85, 32.71), (55.03, 33.02), (54.69, 33.38), (54.24, 33.95), (54.07, 34.77), (53.97, 35.71), (53.94, 36.1), (53.58, 35.96), (53.11, 35.29), (52.83, 34.46), (52.75, 33.43)],
    # Silver Lake (from version 38 traced from a map: one outline, Ivanhoe as the small top lobe, north-up; fenced from version 39)
    [(46.31, 14.5), (46.92, 14.46), (47.29, 15.26), (47.06, 15.39), (47.47, 15.47), (47.81, 16.36), (48.28, 17.65), (48.17, 18.66), (47.6, 19.6), (47.06, 20.23), (46.44, 20.07), (46.31, 19.67), (46.6, 19.02), (46.3, 18.59), (46.29, 17.08), (46.37, 15.42)],
]


OX = 0.0   # horizontal shift of the layout for the profile being drawn, grid units
OY = 0.0   # vertical shift (from version 34 the full map sits 1.5 lower, leaving room at the top)


def px(p):
    return ((p[0] + OX) * G, (p[1] + OY) * G)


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


def smooth_closed(pts, steps=12):
    """Points along the closed Catmull-Rom curve through pts (the same curve the water shapes are drawn with)."""
    n, out = len(pts), []
    for k in range(n):
        p0, p1, p2, p3 = pts[k - 1], pts[k], pts[(k + 1) % n], pts[(k + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        for j in range(steps):
            t = j / steps
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
            out.append((a * p1[0] + b * c1[0] + c * c2[0] + d * p2[0], a * p1[1] + b * c1[1] + c * c2[1] + d * p2[1]))
    return out


def fence(pts, gap=0.35 * G, post_every=0.9 * G):
    """A gray fence line `gap` outside a closed shape, with small round posts along it."""
    curve = smooth_closed(pts)
    n = len(curve)
    area = sum(curve[k - 1][0] * curve[k][1] - curve[k][0] * curve[k - 1][1] for k in range(n))
    sign = -1 if area > 0 else 1   # orientation (SVG y points down), so the normal points outward
    off = []
    for k in range(n):
        a, b = curve[k - 1], curve[(k + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        off.append((curve[k][0] - sign * dy / L * gap, curve[k][1] + sign * dx / L * gap))
    for _ in range(8):   # smooth out small kinks where the shore turns inward (e.g. the Ivanhoe waist)
        off = [((off[k - 2][0] + off[k - 1][0] + off[k][0] + off[(k + 1) % n][0] + off[(k + 2) % n][0]) / 5,
                (off[k - 2][1] + off[k - 1][1] + off[k][1] + off[(k + 1) % n][1] + off[(k + 2) % n][1]) / 5)
               for k in range(n)]
    parts = [f'<path d="{path_d(off)}Z" fill="none" stroke="#9a9a9a" stroke-width="1.6"/>']
    walked, nxt = 0.0, 0.0
    for k in range(n):
        a, b = off[k], off[(k + 1) % n]
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        while nxt <= walked + seg:
            t = (nxt - walked) / seg if seg else 0
            x, y = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="#fff" stroke="#9a9a9a" stroke-width="1.4"/>')
            nxt += post_every
        walked += seg
    return parts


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


BADGE_GAP = {}   # per (route, end) badge distance from the line end at text scale 1, px (default 22)
# end badges set in one row (full map and print): grid x for each (route, end) and the row's grid y; the badges keep
# the routes' left-to-right order but need not sit directly under their line ends
BADGE_ROW = dict(y=45.3, x={("2", 1): 35, ("93", 0): 37, ("D", 0): 40.2, ("B", 1): 42.2, ("10", 1): 57.6, ("92", 1): 59.9})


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
    global T, LT, LROW, OX, OY
    ap = argparse.ArgumentParser(description="Write site/metro/silver-lake-metro[-SERIES]-VERSION.svg/.png")
    ap.add_argument("--series", default="", choices=list(PROFILES), help="variant series, e.g. mobile")
    ap.add_argument("--text", type=float, help="override the profile's text scale (for trying sizes)")
    ap.add_argument("version", type=int, help="version number (for print: the main map version it is based on)")
    args = ap.parse_args()
    prof = PROFILES[args.series]
    T = args.text or prof["text"]
    LT = prof.get("legend_text", T)
    OX = prof.get("shift", 0)
    OY = prof.get("shift_y", 0)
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
    x0, y0, x1, y1 = prof["crop"] or (0, 0, prof["width"], max(MAP_H + OY, legend_bottom(prof["legend_layout"])))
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

    # water; the last WATER shape (Silver Lake) also gets a fence: a gray line a little outside the shore, with posts
    for i, poly in enumerate(WATER):
        pts = [px(p) for p in poly]
        if i == len(WATER) - 1:
            out.extend(fence(pts))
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
    x, y = px((62.4, 10.4))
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

    # (from version 40 Silver Lake carries no name: the fence and nearby stops identify it)
    # Echo Park Lake: a swan instead of a name. From version 43 a swan drawing (scripts/assets/swan.svg, from SVG Repo
    # icon 407567, Twemoji style; colors brightened from version 44) embedded as an image, set in the wider top of the
    # lake, clear of the shore
    cx, cy = px((53.6, 33.55))
    h = 1.15 * G
    data = base64.b64encode((ASSETS / "swan.svg").read_bytes()).decode()
    out.append(f'<image x="{cx - h / 2:.1f}" y="{cy - h / 2:.1f}" width="{h:.1f}" height="{h:.1f}" '
               f'href="data:image/svg+xml;base64,{data}"/>')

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
            if (r, end) in prof.get("badge_at", {}):
                pos = px(prof["badge_at"][(r, end)])
                out.append(badge(r, *pos))
                placed.append(pos)
                continue
            if r == "182" and end == 0:   # 182's west end is Vermont / Sunset; no end badge unless badge_at places one
                continue
            svg_badge, pos = end_badge(r, polys[r], end, with_pos=True)
            if prof.get("badge_row") and (r, end) in BADGE_ROW["x"]:
                pos = px((BADGE_ROW["x"][(r, end)], BADGE_ROW["y"]))
                svg_badge = badge(r, *pos)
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
            x, y = closest(polys[lines[0]], q)[1]   # ring on the first rail line listed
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
        elif kind == "xferh":   # horizontal capsule at the anchor's height, across where each line crosses it
            xs = []
            for r in lines:
                hit = [intersect_lines((a, b), ((0, q[1]), (1, q[1]))) for a, b in zip(polys[r], polys[r][1:])
                       if min(a[1], b[1]) <= q[1] <= max(a[1], b[1]) and a[1] != b[1]]
                xs += [h[0] for h in hit if h] or [closest(polys[r], q)[1][0]]
            a, b = (min(xs), q[1]), (max(xs), q[1])
            out.append(f'<path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" stroke="#111" stroke-width="16" '
                       f'stroke-linecap="round"/><path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" '
                       f'stroke="#fff" stroke-width="10" stroke-linecap="round"/>')
            out.append(label(name, (a[0] + b[0]) / 2, q[1], side, 8 + (b[0] - a[0]) / 2))
        else:  # xfer: capsule across parallel lines
            ps = [closest(polys[r], q)[1] for r in lines]
            ps.sort(key=lambda p: (p[0], p[1]))
            a, b = ps[0], ps[-1]
            out.append(f'<path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" stroke="#111" stroke-width="16" '
                       f'stroke-linecap="round"/><path d="M{a[0]:.1f},{a[1]:.1f} L{b[0]:.1f},{b[1]:.1f}" '
                       f'stroke="#fff" stroke-width="10" stroke-linecap="round"/>')
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            out.append(label(name, mx, my, side, 8 + math.hypot(b[0] - a[0], b[1] - a[1]) / 2))

    for name, gp, side, logo, size in LANDMARKS:
        if name in prof.get("hide", ()):
            continue
        x, y = px(gp)
        if logo:
            data = base64.b64encode((ASSETS / logo).read_bytes()).decode()
            h = size * G
            gray = ''
            if name in GRAY_LANDMARKS:
                if '<filter id="gray-logo"' not in "".join(out):
                    out.append('<filter id="gray-logo"><feColorMatrix type="matrix" values="0 0 0 0 0.45  0 0 0 0 0.45  '
                               '0 0 0 0 0.45  0 0 0 1 0"/></filter>')
                gray = ' filter="url(#gray-logo)"'
            out.append(f'<image x="{x - h / 2:.1f}" y="{y - h / 2:.1f}" width="{h:.1f}" height="{h:.1f}" '
                       f'preserveAspectRatio="xMidYMid meet"{gray} href="data:image/svg+xml;base64,{data}"/>')
            r = h / 2
        else:
            r = 9 * T / 2
            out.append(f'<rect x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" fill="#111"/>')
        if side:
            out.append(label(name, x, y, side, r))

    # title and legend, bottom left
    if prof["legend"]:
        legend(out, prof["legend_layout"])
    if prof.get("footer"):
        # lower right: centered lines, the last one on the baseline of the legend's last row (or near the bottom edge)
        lines = prof["footer"].format(version=args.version, date=prof.get("date", "")).split("\n")
        fs, lead = 12 * T, 12 * T * 1.3
        half = max(len(t) for t in lines) * fs * 0.27          # about half the width of the longest line
        cx = vx + width - 0.75 * G - half
        base = LEGEND_BASELINE if prof["legend"] else vy + height - 0.6 * G
        for i, t in enumerate(lines):
            out.append(f'<text class="foot" x="{cx:.1f}" y="{base - (len(lines) - 1 - i) * lead:.1f}" '
                       f'text-anchor="middle">{t}</text>')
    if prof.get("pdf"):
        finish_pdf(out, svg, png, width, height)
    else:
        finish(out, svg, png, width, height, prof["dpr"])


LEGEND_BASELINE = 0.0   # set by legend(): baseline of its last row


def bus_routes():
    return [r for r in ORDER if LINES[r][2].startswith("Bus ")]


def bus_legend_rows():
    """(color, name) for each bus row in the legend: the drawn buses, then the legend-only ones."""
    return [(LINES[r][0], LINES[r][2]) for r in bus_routes()] + LEGEND_ONLY


def rail_routes():
    return [r for r in ORDER if not LINES[r][2].startswith("Bus ")]


def legend_bottom(layout):
    """Canvas height in grid units needed by the legend (its last row is the last bus row)."""
    return math.ceil(layout["buses"][1] + (len(bus_legend_rows()) - 1) * LROW * LT / G + 0.9)


def legend(out, layout):
    """Title at top left; buses in one column; rail lines, and water / freeways / stations, in two short
    columns whose last rows line up with the last bus row."""
    T, row = LT, LROW   # legend drawn at its own scale
    step = row * T
    tx, ty = layout["title"][0] * G, layout["title"][1] * G
    out.append(f'<text class="title" x="{tx}" y="{ty}">Silver Lake Transit</text>')

    def swatch_line(lx, y, color, extra=""):
        out.append(f'<line x1="{lx}" y1="{y:.1f}" x2="{lx + 34 * T:.1f}" y2="{y:.1f}" stroke="{color}" '
                   f'stroke-width="{W if not extra else 3}" stroke-linecap="round"{extra}/>')

    def text(lx, y, t):
        out.append(f'<text class="leg" x="{lx + 46 * T:.1f}" y="{y + 4.5 * T:.1f}">{t}</text>')

    lx, y0 = layout["buses"][0] * G, layout["buses"][1] * G
    buses = bus_legend_rows()
    for i, (color, name) in enumerate(buses):
        swatch_line(lx, y0 + i * step, color)
        text(lx, y0 + i * step, name)
    last = y0 + (len(buses) - 1) * step   # the short columns end on this row

    lx = layout["rail"] * G
    rails = rail_routes()
    for i, r in enumerate(rails):
        y = last - (len(rails) - 1 - i) * step
        swatch_line(lx, y, LINES[r][0])
        text(lx, y, LINES[r][2])

    lx = layout["misc"] * G
    global LEGEND_BASELINE
    LEGEND_BASELINE = last + 4.5 * T   # baseline of the last legend row ("Metro Rail station"); the footer lines up with it
    y = last - 2 * step
    out.append(f'<rect x="{lx}" y="{y - 7 * T:.1f}" width="{34 * T:.1f}" height="{14 * T:.1f}" rx="{7 * T:.1f}" '
               f'fill="#a9d4f5" stroke="#6fb0e3"/>')
    text(lx, y, "Silver Lake and Echo Park lakes; LA River")
    y += step
    swatch_line(lx, y, "#b9b9b9", ' stroke-dasharray="0.1 6"')
    text(lx, y, "Freeways: 101, 110, 5, 2")
    y += step
    out.append(f'<circle cx="{lx + 17 * T:.1f}" cy="{y:.1f}" r="{9 * T:.1f}" fill="#fff" stroke="#111" stroke-width="3"/>'
               f'<circle cx="{lx + 17 * T:.1f}" cy="{y:.1f}" r="{3.5 * T:.1f}" fill="#fff" stroke="#111" stroke-width="2"/>')
    text(lx, y, "Metro Rail station")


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
