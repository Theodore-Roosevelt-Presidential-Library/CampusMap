#!/usr/bin/env python3
"""Build plan3d.json: rooms redrawn from the construction drawings, as simple solids the viewer adds to the Inside view.

Run from this folder:  python3 build_plan3d.py     (needs shapely and mapbox-earcut)
Writes ../../plan3d.json

Everything is typed in model units (x east, z south), read off sheets A201/A202 of the conformed set after fitting them to the
model's shell. The outer edge follows the model's own walls and glass, so floors never poke through them. Back-of-house rooms are
drawn as plain blocks, the same way the published exhibit map masks them. The viewer cuts the older interior mesh away inside
"replace" and draws these solids in its place.
"""
import json, math, os
import numpy as np, mapbox_earcut as earcut
from shapely.geometry import Polygon, Point, LineString, MultiPolygon
from shapely.ops import unary_union

Y1 = 1.179; H = 0.27                      # main-floor height, wall height shown in the cutaway
OUT = {}                                  # material -> ([positions], [indices])

def add(mat, pos, idx):
    P, I = OUT.setdefault(mat, ([], [])); o = len(P) // 3
    P.extend(round(float(v), 3) for v in pos); I.extend(int(i) + o for i in idx)
def polys(g):
    if g.is_empty: return []
    if isinstance(g, Polygon): return [g]
    return [p for p in getattr(g, 'geoms', []) if isinstance(p, Polygon) and p.area > 1e-5]
def prism(mat, geom, y0, y1):
    """Top face and sides of a flat-topped solid over a polygon (holes allowed)."""
    for p in polys(geom):
        p = p.simplify(0.002); rings = [list(p.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in p.interiors]
        V = np.array([q for r in rings for q in r], float); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        T = earcut.triangulate_float64(V, ends)
        add(mat, [c for x, z in V for c in (x, y1, z)], T)
        for r in rings:
            for a, b in zip(r, r[1:] + r[:1]):
                add(mat, [a[0], y0, a[1], a[0], y1, a[1], b[0], y1, b[1], b[0], y0, b[1]], [0, 1, 2, 0, 2, 3])
REGIONS = []; GLASS = []; DROP = []
def region(outline=None, level=1):
    """Close the solids drawn so far into one region; the viewer cuts the older mesh away inside its (convex) outline."""
    REGIONS.append({'level': level, 'replace': [[round(x, 3), round(z, 3)] for x, z in list(outline.convex_hull.exterior.coords)[:-1]] if outline is not None else None,
                    'solids': [{'mat': m, 'pos': P, 'idx': I} for m, (P, I) in OUT.items()]})
    print(len(REGIONS), {m: len(I) // 3 for m, (P, I) in OUT.items()}); OUT.clear()
def earth_wall(line, w=0.04, clip=None):
    """A rammed-earth wall along a centre line, drawn in bands the way the real walls show their layers."""
    g = LineString(line).buffer(w, cap_style=2, join_style=1)
    if clip is not None: g = g.intersection(clip)
    n = 5
    for i in range(n): prism('earthA' if i % 2 == 0 else 'earthB', g, Y1 + H * 1.25 * i / n, Y1 + H * 1.25 * (i + 1) / n)
def box(mat, c, d, half_len, half_w, y0, y1):
    """A box centred at c, lying along direction d."""
    d = np.array(d, float); d /= np.hypot(*d); c = np.array(c, float)
    prism(mat, LineString([c - d * half_len, c + d * half_len]).buffer(half_w, cap_style=2), y0, y1)
def table(c, d, half_len, y=Y1, stools=4, mat='table', seat='stool'):
    """A long table with a row of seats down each side."""
    d = np.array(d, float); d /= np.hypot(*d); n = np.array([-d[1], d[0]]); c = np.array(c, float)
    box(mat, c, d, half_len, 0.036, y + 0.02, y + 0.026); box(mat, c, d, half_len * 0.9, 0.008, y, y + 0.02)
    for i in range(stools):
        t = (i + 0.5) / stools * 2 - 1
        for sgn in (-1, 1): box(seat, c + d * half_len * t + n * sgn * 0.062, d, 0.016, 0.016, y, y + 0.015)
def wall(mat, a, b, gaps=(), w=0.014, y0=Y1, y1=Y1 + H):
    """A straight wall from a to b, with door gaps given as (t0, t1) fractions of its length."""
    a, b = np.array(a, float), np.array(b, float); cuts = [0.0] + [t for g in gaps for t in g] + [1.0]
    for t0, t1 in zip(cuts[::2], cuts[1::2]):
        if t1 - t0 > 1e-3: prism(mat, LineString([a + (b - a) * t0, a + (b - a) * t1]).buffer(w, cap_style=2), y0, y1)
def steps(mat, a, b, w, rise, n=7, base=0.0):
    a, b = np.array(a, float), np.array(b, float)
    for i in range(n):
        prism(mat, LineString([a + (b - a) * i / n, a + (b - a) * (i + 1) / n]).buffer(w, cap_style=2), Y1, Y1 + base + rise * (i + 1) / n)
def sector(c, r0, r1): return Point(c).buffer(r1, 48).difference(Point(c).buffer(r0, 48)) if r0 > 0 else Point(c).buffer(r1, 48)
lerp = lambda a, b, t: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

# ================= East Wing, main floor =================
# Outer edge, from the model's walls and glass: Breezeway face, the north corner, the stage wall, then a straight cut through back of house.
FACE0, FACE1 = (-26.46, -74.90), (-24.61, -77.26)
CURVE = [(-24.20, -77.76), (-23.95, -77.95), (-23.65, -78.08), (-23.35, -78.10), (-23.12, -78.00)]      # the hall's curved glass end, from the drawings
FOOT = Polygon([FACE0, FACE1] + CURVE + [(-23.03, -77.80), (-21.84, -76.26),
                (-21.93, -76.19), (-23.38, -74.80), (-24.45, -73.95), (-26.24, -73.51), (-26.40, -73.68), (-26.56, -73.86), (-26.66, -74.02),
                (-26.72, -74.25), (-26.70, -74.50), (-26.61, -74.71)])
VEST = Polygon([(-25.73, -76.23), (-25.48, -76.53), (-25.13, -76.22), (-25.39, -75.93)])          # Vestibule E199, half outside the glass line
# Auditorium E110: west, north, east and south corners. The north-to-east side is the window wall behind the stage.
AW, AN, AE, AS = (-24.73, -76.70), (-23.03, -77.80), (-21.88, -76.30), (-23.65, -75.35)
AUD = Polygon([AW, AN, AE, AS]); STAGE_C = lerp(AN, AE, 0.5)
# Back of house and service blocks (masked)
BLOCKS = [
  [(-24.68, -76.25), (-24.506, -76.42), (-23.99, -75.78), (-24.30, -75.68)],                       # elevator, lift, AV control
  [AS, AE, (-21.93, -76.19), (-23.38, -74.80), (-23.62, -75.00)],                                  # green rooms, storage
]
blocks = unary_union([Polygon(b) for b in BLOCKS]).intersection(FOOT.union(VEST))
# The elevator door faces the lobby, in the solid wall between the two Auditorium stairs (door drawn from directions.json).

prism('concrete', FOOT.union(VEST).difference(AUD), Y1 - 0.004, Y1 + 0.002)
prism('mass', blocks.difference(AUD), Y1, Y1 + H)
# East Stair A, the stair to the upper floor: steps between walls, entered from the classroom hall. Storage stays a plain block.
M1 = Polygon([(-25.90, -75.62), (-25.61, -75.99), (-24.98, -75.42), (-25.30, -75.12)])
SA0, SA1, SA2 = (-25.20, -75.23), (-25.09, -75.35), (-25.40, -75.70)          # an L: in from the hall door, then left and up along the lobby wall
strip = LineString([(-25.265, -75.135), SA0, SA1, SA2]).buffer(0.07, cap_style=2, join_style=2).intersection(M1)
prism('mass', M1.difference(strip.buffer(0.012)), Y1, Y1 + H)
steps('step', SA0, SA1, 0.065, 0.06, n=3); prism('step', Point(SA1).buffer(0.07, 1), Y1, Y1 + 0.06)
steps('step', SA1, SA2, 0.065, H - 0.06, n=9, base=0.06)
# Classroom front: timber slats with punched windows, not a full glass wall (from the exterior photographs)
CF0, CF1 = FACE0, (-25.90, -75.62)
wall('slat', CF0, CF1, gaps=[(0.12, 0.30), (0.42, 0.60), (0.70, 0.88)], w=0.016, y1=Y1 + 0.36)
wall('slat', CF0, CF1, w=0.016, y1=Y1 + 0.08)
# Public restrooms and the coat check, off the classroom hall: rooms with partitions and door gaps, no fixtures
RA, RB, RC, RD, RE = (-24.99, -75.11), (-24.88, -75.28), (-24.12, -74.62), (-24.45, -73.95), (-25.72, -74.28)
def restroom(O, u, v, s0, s1, d1, stalls=None, urinals=None, sinks=None, door=None, far_gap=()):
    """One restroom against a plumbing wall (the line through O along u). d1 is its depth on the v side (negative for the other side).
    Stalls and urinals stand against the plumbing wall; the sink counter is placed at its own depth; door = gap in the s0 end wall."""
    O = np.array(O, float); u = np.array(u, float); v = np.array(v, float); sg = 1 if d1 > 0 else -1
    pt = lambda a, d: tuple(O + u * a + v * d)
    wall('partition', pt(s0, d1), pt(s1, d1), gaps=far_gap); wall('partition', pt(s1, 0), pt(s1, d1))
    wall('partition', pt(s0, 0), pt(s0, d1), gaps=[door] if door else ())
    if stalls:
        a, b, n = stalls; w = (b - a) / n
        for q in range(n + 1): wall('partition', pt(a + q * w, 0), pt(a + q * w, sg * 0.15), w=0.004, y1=Y1 + H * 0.6)
        for q in range(n):
            wall('partition', pt(a + q * w, sg * 0.15), pt(a + (q + 0.45) * w, sg * 0.15), w=0.004, y1=Y1 + H * 0.6)
            box('white', pt(a + (q + 0.5) * w, sg * 0.045), v, 0.02, 0.013, Y1, Y1 + 0.02)
    if urinals:
        a, b, n = urinals
        for q in range(n): box('white', pt(a + (q + 0.5) * (b - a) / n, sg * 0.022), v, 0.009, 0.009, Y1 + 0.015, Y1 + 0.05)
    if sinks:
        a, b, d = sinks; box('white', pt((a + b) / 2, d), u, (b - a) / 2, 0.02, Y1 + 0.026, Y1 + 0.034); box('partition', pt((a + b) / 2, d), u, (b - a) / 2 - 0.006, 0.014, Y1, Y1 + 0.026)
    return pt
# Public restrooms off the classroom hall (sheet A201): Women and Men back to back on one plumbing wall, an all-gender room and a
# family room either side of the short corridor that leads in.
_ru, _rv = np.array([0.755, 0.656]), np.array([-0.656, 0.755]); RO = (-24.85, -74.50)
wall('partition', tuple(np.array(RO) + _ru * -0.02), tuple(np.array(RO) + _ru * 0.72))
restroom(RO, _ru, _rv, -0.02, 0.72, -0.26, stalls=(0.08, 0.62, 6), sinks=(0.24, 0.56, -0.232), door=(0.25, 0.6))      # Women
restroom(RO, _ru, _rv, -0.02, 0.62, 0.31, stalls=(0.26, 0.56, 3), urinals=(0.03, 0.18, 3), sinks=(0.08, 0.34, 0.282), door=(0.3, 0.62))   # Men
def small_room(s0, s1, d0, d1, door_side):
    O = np.array(RO); pt = lambda a, d: tuple(O + _ru * a + _rv * d)
    wall('partition', pt(s0, d0), pt(s1, d0), gaps=[(0.3, 0.7)] if door_side == 'd0' else ()); wall('partition', pt(s0, d1), pt(s1, d1), gaps=[(0.3, 0.7)] if door_side == 'd1' else ())
    wall('partition', pt(s0, d0), pt(s0, d1)); wall('partition', pt(s1, d0), pt(s1, d1))
    far = d1 if door_side == 'd0' else d0; inn = -0.045 if door_side == 'd0' else 0.045
    box('white', pt(s0 + 0.06, far + inn), _rv, 0.02, 0.013, Y1, Y1 + 0.02); box('white', pt(s1 - 0.06, far + inn * 0.6), _ru, 0.022, 0.016, Y1 + 0.02, Y1 + 0.034)
small_room(-0.45, -0.22, -0.38, -0.15, 'd1')                                                                         # all-gender
small_room(-0.42, -0.18, 0.14, 0.40, 'd0')                                                                           # family
# Coat check (sheet A201): an open counter at the hall end of the wall, the closet behind a solid dark wall beyond it.
_rb, _rc = np.array(RB), np.array(RC); _cn = np.array([-0.656, 0.755]) * 0.17
cc = lambda t, d=0.0: tuple(_rb + (_rc - _rb) * t + _cn * d)
prism('mass', Polygon([cc(0.38, 0.06), cc(1.0, 0.06), cc(1.0, 1), cc(0.38, 1)]), Y1, Y1 + H)
wall('slat', cc(0.03), cc(0.36), w=0.018, y1=Y1 + 0.035); wall('table', cc(0.04, 0.72), cc(0.36, 0.72), w=0.012, y1=Y1 + 0.1)
wall('partition', cc(0.0), cc(0.0, 0.9), gaps=[(0.3, 0.8)]); wall('partition', cc(0.38), cc(0.38, 0.9))
wall('char', cc(0.38, -0.03), cc(1.0, -0.03), w=0.012, y1=Y1 + H + 0.004)

# Auditorium: wood-block stage against the window wall, a flat front aisle, then curved tiers of seats rising to the back.
R_STAGE, R_FRONT, STEP = 0.68, 0.92, 0.145
prism('carpet', AUD, Y1 - 0.004, Y1 + 0.004)
# The stage (sheet A201) is not a half-round: its front is a shallow arc that follows the seating rows, its back is the straight window wall.
def arc3(p1, p2, p3, n=24):
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3; d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    cx = ((x1**2 + y1**2) * (y2 - y3) + (x2**2 + y2**2) * (y3 - y1) + (x3**2 + y3**2) * (y1 - y2)) / d
    cy = ((x1**2 + y1**2) * (x3 - x2) + (x2**2 + y2**2) * (x1 - x3) + (x3**2 + y3**2) * (x2 - x1)) / d
    r = np.hypot(x1 - cx, y1 - cy); a1, a2, a3 = (np.arctan2(q[1] - cy, q[0] - cx) for q in (p1, p2, p3))
    a2 = a1 + ((a2 - a1 + np.pi) % (2 * np.pi) - np.pi); a3 = a2 + ((a3 - a2 + np.pi) % (2 * np.pi) - np.pi)
    return [(cx + r * np.cos(t), cy + r * np.sin(t)) for t in np.linspace(a1, a3, n)]
STAGE = Polygon(arc3((-23.14, -77.36), (-22.97, -76.78), (-22.45, -76.33)) + [(-22.10, -76.50), (-22.88, -77.64)]).intersection(AUD)
prism('wood', STAGE, Y1, Y1 + 0.03)
GLASS.append([(-22.17, -76.72), (-22.02, -76.46)]); DROP.append([(-22.17, -76.72), (-21.97, -76.42)])                 # the window wall runs the full width of the stage
# The two lobby entrances: all you see from the lobby is a stair at each end of the elevator block. Each climbs to a small sound lock
# in a back corner of the room; you go through its first doors, turn, and go through a second pair into the top of the seating.
U = np.array([AS[0] - AW[0], AS[1] - AW[1]]); LSW = float(np.hypot(*U)); U /= LSW; N = np.array([U[1], -U[0]])     # along the lobby wall; into the room
sd = lambda s_, d_: tuple(np.array(AW) + U * s_ + N * d_)
TOP = Y1 + 0.02 + 0.013 * 10                                                                                        # height of the back row
LOCKS = [dict(s0=0.12, s1=0.44, door=0.284, end=0.44), dict(s0=1.14, s1=1.46, door=1.297, end=1.14)]; LD = 0.20
locks = unary_union([Polygon([sd(k['s0'], 0), sd(k['s1'], 0), sd(k['s1'], LD), sd(k['s0'], LD)]) for k in LOCKS])
seats_in = AUD.buffer(-0.10).difference(locks.buffer(0.06))
for i in range(11):
    r0 = R_FRONT + STEP * i; top = Y1 + 0.02 + 0.013 * i
    prism('carpet', sector(STAGE_C, r0, r0 + STEP + 0.002).intersection(AUD), Y1, top)
    prism('seat', sector(STAGE_C, r0 + 0.045, r0 + 0.10).intersection(seats_in), top, top + 0.028)
wall('wood', AW, AN, gaps=[(0.33, 0.41)])                 # north-west side, door from the Prefunction hall
wall('wood', AW, AS, gaps=[((k['door'] - 0.05) / LSW, (k['door'] + 0.05) / LSW) for k in LOCKS])     # lobby side, a door at the top of each stair
wall('wood', AS, AE)
prism('carpet', locks, Y1, TOP)
for k in LOCKS:
    far = k['s0'] if k['end'] == k['s1'] else k['s1']
    wall('wood', sd(far, 0), sd(far, LD), y0=TOP); wall('wood', sd(k['s0'], LD), sd(k['s1'], LD), y0=TOP)
    wall('wood', sd(k['end'], 0), sd(k['end'], LD), gaps=[(0.25, 0.75)], y0=TOP)                       # second pair of doors
# The two open stairs in the lobby that climb to the back rows
for k in LOCKS: steps('step', sd(k['door'], -0.30), sd(k['door'], 0), 0.07, TOP - Y1)
for k in LOCKS:                                                                                                    # each stair runs between walls
    for o in (-0.085, 0.085): wall('wood', sd(k['door'] + o, -0.31), sd(k['door'] + o, 0), y1=TOP + H)
print('lock points', [[tuple(round(float(v), 3) for v in sd(*q)) for q in ((k['door'], -0.33), (k['door'], 0), (k['door'], 0.1), (k['end'], 0.1), (k['end'] + (0.09 if k['end'] == k['s1'] else -0.09), 0.11))] for k in LOCKS], round(TOP - Y1, 3))

# Classrooms: partitions with door gaps (the outer glass comes from the model)
wall('partition', (-26.31, -75.10), (-25.78, -74.60))                                              # between the two classrooms
wall('partition', (-25.30, -75.12), (-25.78, -74.60), gaps=[(0.70, 0.90)])                         # Classroom 1, hall side
wall('partition', (-25.78, -74.60), (-26.50, -73.93), gaps=[(0.16, 0.34)])                         # Classroom 2, hall side

# Classroom tables, in rows down each room (from the classroom rendering)
FD = (0.616, -0.788); FN = np.array([0.788, 0.616])
for c0, hl in (((-25.93, -75.22), 0.22), ((-26.28, -74.72), 0.17)):
    for o in (-0.15, 0.0, 0.15): table(np.array(c0) + FN * o, FD, hl, stools=5, mat='table', seat='chair')
# Everything else on this side of the classroom hall is staff space (corridors, janitor, MEP, support lounge, the stair to the
# service rooms): one plain block, so nothing reads as a way round behind the restrooms or the fireplace.
_rp = lambda a, d: tuple(np.array(RO) + _ru * a + _rv * d)
RZ = Polygon([_rp(-0.51, -0.40), _rp(0.73, -0.40), _rp(0.73, 0.02), _rp(0.63, 0.02), _rp(0.63, 0.42), _rp(-0.51, 0.42)])
BZ = Polygon([RB, RC, (-23.88, -74.86), (-23.62, -75.00), (-23.38, -74.80), (-24.45, -73.95), (-26.24, -73.51), (-26.30, -73.60), RE, RA]).intersection(FOOT)
prism('mass', BZ.difference(RZ.buffer(0.012)).difference(Polygon([cc(-0.02, -0.2), cc(1.02, -0.2), cc(1.02, 1.05), cc(-0.02, 1.05)])), Y1, Y1 + H)
# The fireplace is in the angled corner at the far end of that dark wall, with a long stone hearth bench curving round to it.
wall('char', RC, (-23.88, -74.86), w=0.03, y1=Y1 + H + 0.004)
prism('fire', Point(-24.02, -74.775).buffer(0.024, 8), Y1 + 0.012, Y1 + 0.05)
prism('step', LineString([cc(0.58, -0.24), cc(0.9, -0.24), (-24.10, -74.76), (-23.98, -74.86)]).buffer(0.035, cap_style=2, join_style=1), Y1, Y1 + 0.016)
# Cut the older mesh a little past the Breezeway face (it has stray blocks there) but only just past the other sides.
PUSH = Polygon([FACE0, FACE1, (FACE1[0] - 0.158, FACE1[1] - 0.123), (FACE0[0] - 0.158, FACE0[1] - 0.123)])
# The north corner beside the Auditorium is glass with a door (the model draws it as a solid wall).
GLASS.append([FACE1] + CURVE + [(-23.03, -77.80)])
DROP.append([FACE1, (-24.53, -77.39), (-23.73, -77.93), (-23.49, -78.02), (-23.36, -78.01), (-23.03, -77.80)])   # the model's straight wall across the corner
# The hall along the glass: a bench against the slatted wall of the Auditorium
_o = np.array([-0.543, -0.84]) * 0.05
box('wood', np.array(lerp(AW, AN, 0.62)) + _o, (AN[0] - AW[0], AN[1] - AW[1]), 0.12, 0.022, Y1, Y1 + 0.016)
box('char', np.array(lerp(AW, AN, 0.62)) + _o, (AN[0] - AW[0], AN[1] - AW[1]), 0.12, 0.022, Y1 + 0.016, Y1 + 0.018)
PUSH_N = Polygon([FACE1, (-23.03, -77.80), (-22.85, -78.10), (-23.50, -78.35), (-24.60, -77.70)])                     # and past the north corner
region(FOOT.union(VEST).union(PUSH).union(PUSH_N).buffer(0.03, join_style=2))

# ================= West Wing, north-east end: Museum Store, Exhibit Exit, end of the galleries =================
# Visitors leave the last gallery (The People's Library) by the Exhibit Exit, a passage between two rammed-earth walls that opens
# into the Main Lobby. The Museum Store is on the far side of the east wall; a solid wall separates it from the galleries.
R = Polygon([(-27.00, -78.55), (-25.15, -78.50), (-24.30, -79.60), (-24.13, -80.00), (-24.58, -80.85), (-25.95, -80.05)])
prism('concrete', R.buffer(0.025, join_style=2), Y1 - 0.004, Y1 + 0.002)
W_EARTH = [(-26.57, -78.62), (-26.40, -78.90), (-26.32, -79.30), (-26.24, -79.60), (-26.02, -79.93), (-25.95, -80.03)]
E_EARTH = [(-25.50, -78.75), (-25.70, -79.05), (-25.84, -79.35), (-25.85, -79.55), (-25.76, -79.68)]
prism('mass', Polygon([(-27.05, -78.82), (-25.97, -80.03)] + W_EARTH[::-1][1:]).intersection(R), Y1, Y1 + H)          # electrical and storage
prism('mass', Polygon([(-25.25, -80.15), (-25.13, -79.82), (-24.65, -79.95), (-24.85, -80.62)]), Y1, Y1 + H)        # store back of house
earth_wall(W_EARTH, clip=R); earth_wall(E_EARTH, clip=R)
wall('wood', (-25.74, -79.64), (-25.30, -79.76), w=0.03, y1=Y1 + 0.09)                                               # store display counter
wall('gallery', (-25.50, -79.92), (-24.60, -80.83), w=0.02)                                                          # the wall between the store and the galleries
wall('gallery', (-25.97, -80.03), (-25.76, -80.19), w=0.02)
# Store fixtures, from the store photograph: tall shelving on the back walls, low display tables on the floor, the till near the lobby
wall('table', (-25.11, -79.79), (-24.67, -79.91), gaps=[(0.42, 0.60)], w=0.02, y1=Y1 + 0.2); wall('table', (-25.46, -79.88), (-25.28, -80.07), w=0.02, y1=Y1 + 0.2)
wall('table', (-24.63, -79.99), (-24.80, -80.56), w=0.02, y1=Y1 + 0.2)
_sd = np.array([0.611, -0.791]); _sp = np.array([0.791, 0.611])                                                       # display tables: two rows of timber cubes with dark tops
for r in range(2):
    for k in range(4):
        c = np.array([-25.22, -79.32]) + _sd * 0.14 * k + _sp * 0.15 * r
        box('table', c, _sd, 0.04, 0.036, Y1, Y1 + 0.03); box('stool', c, _sd, 0.042, 0.038, Y1 + 0.03, Y1 + 0.034)
for c in ((-25.40, -79.00), (-25.33, -79.10)): box('table', c, _sd, 0.04, 0.035, Y1, Y1 + 0.034)                      # the till
box('table', (-24.44, -80.42), (-0.45, -0.85), 0.13, 0.02, Y1, Y1 + 0.016)                                           # bench in the window bay
region(R.buffer(0.02, join_style=2))

# ================= Main Lobby =================
# The long wall on the gallery side is rammed earth, curving round at the entrance end. The ticketing desks stand along it and the
# round timber benches sit by the Breezeway glass.
LOB = Polygon([(-26.86, -76.64), (-26.46, -76.89), (-25.15, -78.50), (-27.00, -78.55), (-27.90, -77.33)])
L_EARTH = [(-27.90, -77.33), (-27.65, -77.38), (-27.45, -77.55), (-26.98, -78.20)]
prism('concrete', LOB.buffer(0.025, join_style=2), Y1 - 0.004, Y1 + 0.002)
prism('mass', Polygon(L_EARTH + [(-27.00, -78.55)]), Y1, Y1 + H)                                                    # security, behind the wall
earth_wall(L_EARTH, clip=LOB.buffer(0.03))
for t in (0.2, 0.5, 0.8):                                                                                           # membership, ticketing, information
    c = np.array(lerp(L_EARTH[2], L_EARTH[3], t)) + np.array([0.82, 0.57]) * 0.10
    box('table', c, (L_EARTH[3][0] - L_EARTH[2][0], L_EARTH[3][1] - L_EARTH[2][1]), 0.12, 0.03, Y1, Y1 + 0.03)
BC = (-26.32, -77.78)                                                                                               # benches: a round one between two arcs
prism('table', Point(BC).buffer(0.07, 24), Y1, Y1 + 0.014)
ring = Point(BC).buffer(0.24, 40).difference(Point(BC).buffer(0.17, 40))
for ang in (128, 308):
    a0, a1 = np.radians(ang - 55), np.radians(ang + 55)
    wedge = Polygon([BC] + [(BC[0] + 0.5 * np.cos(a), BC[1] + 0.5 * np.sin(a)) for a in np.linspace(a0, a1, 12)])
    prism('table', ring.intersection(wedge), Y1, Y1 + 0.013)
region(LOB.buffer(0.02, join_style=2))

# ================= Lockers: a curved timber wall of lockers with a bench along its foot, ending in a rammed-earth pier =================
LK = LineString([(-28.68, -76.08), (-28.30, -76.33), (-28.08, -76.52), (-27.98, -76.75), (-28.05, -76.98), (-28.25, -77.15), (-28.50, -77.22)])
prism('table', LK.buffer(0.03, cap_style=2, join_style=1), Y1, Y1 + H)
_in = max((LK.offset_curve(0.055), LK.offset_curve(-0.055)), key=lambda g: -g.distance(Point(-28.6, -76.65)))
prism('table', _in.buffer(0.025, cap_style=2, join_style=1), Y1, Y1 + 0.016)
earth_wall([(-28.50, -77.22), (-28.64, -77.22)])
region()

# ================= West Wing restrooms, beside the lockers (sheet A201) =================
_wu, _wv = np.array([0.743, 0.669]), np.array([-0.669, 0.743]); WO = (-29.65, -77.28)
restroom(WO, _wu, _wv, -0.05, 0.85, -0.27, stalls=(0.06, 0.60, 6), sinks=(0.64, 0.82, -0.24), door=None, far_gap=[(0.86, 0.97)])   # Women
restroom(WO, _wu, _wv, -0.05, 0.85, 0.27, stalls=(0.0, 0.27, 3), urinals=(0.34, 0.50, 3), sinks=(0.60, 0.80, 0.24), door=None, far_gap=[(0.86, 0.97)])   # Men
region()

# ================= Salt+Scoria =================
# A curved glass room at the end of the West Wing: the servery with its dark tile wall and timber counter on the inside, long shared
# tables with stools across the floor, and a few lounge chairs by the glass (from the cafe renderings).
CAFE = Polygon([(-27.90, -75.95), (-28.50, -75.50), (-28.75, -75.30), (-29.20, -75.17), (-29.55, -75.27), (-29.78, -75.45), (-30.03, -75.80),
                (-29.95, -76.35), (-29.45, -76.60), (-28.85, -76.20)])
prism('concrete', CAFE.buffer(0.025, join_style=2), Y1 - 0.004, Y1 + 0.002)
wall('char', (-29.95, -76.35), (-29.45, -76.60), w=0.02); wall('char', (-29.45, -76.60), (-28.85, -76.20), w=0.02); wall('char', (-30.03, -75.80), (-29.95, -76.35), w=0.02)
wall('table', (-29.517, -76.50), (-28.917, -76.10), w=0.022, y1=Y1 + 0.03)                                          # servery counter
wall('table', (-29.90, -76.25), (-29.517, -76.50), w=0.022, y1=Y1 + 0.03)
for c in ((-29.55, -75.98), (-29.28, -75.86), (-29.02, -75.78), (-28.76, -75.80), (-28.50, -75.94), (-29.52, -75.66), (-29.22, -75.50), (-28.92, -75.48), (-28.62, -75.66)): table(c, (0.82, -0.57), 0.11, stools=0)
for c in ((-28.30, -75.86), (-28.18, -75.94), (-28.42, -75.78)): box('chair', c, (0.8, -0.6), 0.028, 0.028, Y1, Y1 + 0.016)
region(CAFE.buffer(0.02, join_style=2))

# ================= Breezeway deck =================
# The Breezeway is a timber deck that runs out past the north end of the building, with rows of rocking chairs facing the Badlands.
DECK = Polygon([(-28.00, -75.90), (-27.23, -76.38), (-26.86, -76.64), (-26.46, -76.89), (-25.15, -78.50), (-24.60, -79.25), (-23.60, -78.25),
                (-23.65, -78.08), (-23.95, -77.95), (-24.20, -77.76), (-24.61, -77.26), (-26.46, -74.90), (-26.61, -74.71), (-26.72, -74.50), (-27.90, -75.00)])
prism('deck', DECK, Y1 - 0.008, Y1 - 0.002)
def chairs(a, b, n, facing):
    f = np.array(facing, float); f /= np.hypot(*f)
    for i in range(n):
        c = np.array(lerp(a, b, (i + 0.5) / n))
        box('chair', c, f, 0.028, 0.026, Y1, Y1 + 0.013); box('chair', c - f * 0.028, (-f[1], f[0]), 0.026, 0.005, Y1, Y1 + 0.04)
chairs((-24.72, -79.02), (-23.80, -78.30), 10, (0.615, -0.787))                                                     # along the north edge, facing out to the national park
region()

# ================= The People's Library: low dark seating blocks facing the windows to the national park =================
for c, d, hl in (((-25.05, -80.95), (0.5, 0.86), 0.06), ((-25.22, -80.82), (0.9, 0.4), 0.05), ((-25.30, -81.02), (0.3, 0.95), 0.07),
                 ((-25.12, -81.16), (0.8, 0.6), 0.05), ((-25.45, -80.90), (0.6, 0.8), 0.06), ((-25.42, -81.18), (1, 0.1), 0.05)):
    box('char', c, d, hl, 0.04, Y1, Y1 + 0.014)
region()

# ================= Upper floor (sheet A202) =================
# Open to visitors: the stair and elevator arrival, Reception, the aisle past the open office and the Executive Board Room at the
# curved end. Offices, meeting rooms and service rooms stay a plain block.
Y2 = 1.659; H2 = 0.2
d2 = np.array([0.617, -0.787]); n2 = np.array([0.787, 0.617]); W0 = np.array([-26.40, -75.22])
WA, N1 = (-24.93, -77.07), (-24.72, -76.92); WS = tuple(W0 - d2 * 0.34)
CURVE2 = [WS, (-26.76, -74.72), (-26.82, -74.48), (-26.74, -74.22), (-26.56, -74.02), (-26.38, -73.93)]
FA, FB, B2, B3 = (-25.47, -75.64), (-26.27, -74.66), (-26.02, -74.45), (-26.22, -74.02)
STA, STB = (-25.60, -75.80), (-25.22, -75.52)                                                                        # East Stair A arrives at its west end
FL2 = Polygon([WA, N1, (-24.506, -76.42), (-24.68, -76.25), (-24.30, -75.68), (-24.78, -75.50), (-25.24, -75.46), FA, FB, B2, B3] + CURVE2[::-1]).buffer(0)
PRIV = Polygon([FA, FB, B2, B3, CURVE2[-1], (-26.15, -73.62), (-25.75, -73.25), (-24.30, -74.70), (-24.78, -75.50), (-25.24, -75.46)])
well = LineString([STA, STB]).buffer(0.065, cap_style=2)
prism('concrete', FL2.buffer(0.02, join_style=2).difference(well), Y2 - 0.004, Y2 + 0.002)
prism('mass', PRIV, Y2, Y2 + H2); prism('mass', Polygon(BLOCKS[0]), Y2, Y2 + H2)
_sd2 = (np.array(STB) - np.array(STA)); _sd2 /= np.hypot(*_sd2); _sn2 = np.array([-_sd2[1], _sd2[0]])
for sg in (-1, 1): wall('slat', tuple(np.array(STA) + _sn2 * 0.072 * sg), tuple(np.array(STB) + _sn2 * 0.072 * sg), w=0.006, y1=Y2 + 0.04)   # slat guard round the stair opening
wall('slat', tuple(np.array(STB) - _sn2 * 0.072), tuple(np.array(STB) + _sn2 * 0.072), w=0.006, y1=Y2 + 0.04)
wall('table', tuple(np.array(FA) - n2 * 0.012), tuple(np.array(FB) - n2 * 0.012), gaps=[(0.12, 0.2), (0.42, 0.5), (0.72, 0.8)], w=0.008, y1=Y2 + H2)   # timber-framed office fronts
wall('partition', WS, FB, gaps=[(0.45, 0.68)], y1=Y2 + H2)                                                           # Board Room wall and door
wall('partition', WA, N1, y1=Y2 + H2); wall('partition', N1, (-24.506, -76.42), y1=Y2 + H2)
table((-26.38, -74.38), (0.45, 0.35), 0.16, y=Y2, stools=6, mat='table', seat='leather')                             # Executive Board Room: one long table
for t in (-0.12, 0.12, 0.36, 0.60):                                                                                  # open office: desks at right angles to the windows
    box('partition', W0 + n2 * 0.16 + d2 * t, n2, 0.10, 0.04, Y2, Y2 + 0.024)
wall('slat', (-25.18, -75.57), (-24.80, -75.50), w=0.014, y1=Y2 + H2)                                                # Reception: slatted wall, desk in front of it
box('table', (-25.02, -75.70), (0.98, 0.18), 0.13, 0.028, Y2, Y2 + 0.032)
RT = np.array([-25.15, -76.38]); prism('table', Point(*RT).buffer(0.065, 24), Y2 + 0.022, Y2 + 0.027); prism('table', Point(*RT).buffer(0.012, 8), Y2, Y2 + 0.022)
for k in range(6): a = k * np.pi / 3; box('chair', RT + np.array([np.cos(a), np.sin(a)]) * 0.095, (1, 0), 0.016, 0.016, Y2, Y2 + 0.016)
TM = np.array([-25.45, -76.05])                                                                                      # the terrain model on its round base
prism('table', Point(*TM).buffer(0.05, 20), Y2, Y2 + 0.024); prism('earthB', Point(*TM).buffer(0.078, 24), Y2 + 0.024, Y2 + 0.031); prism('earthA', Point(*(TM + [0.01, -0.012])).buffer(0.035, 12), Y2 + 0.031, Y2 + 0.038)
box('leather', (-24.92, -76.62), d2, 0.06, 0.025, Y2, Y2 + 0.016)
wall('table', (-24.90, -77.00), (-24.75, -76.89), w=0.02, y1=Y2 + 0.03)                                              # pantry counter
region(FL2.union(PRIV).buffer(0.3), level=2)

# ================= Temporary Exhibition gallery (W120): pine floor and white walls, an empty room between shows =================
TG = [(-28.25, -77.52), (-25.78, -80.20), (-26.62, -81.00), (-29.08, -78.23)]                                        # SE, NE, NW, SW corners, from sheet A201
tg = Polygon(TG).buffer(-0.035, join_style=2); tc = list(tg.exterior.coords)[:-1]
prism('pine', tg, Y1, Y1 + 0.005)
ti = sorted(range(4), key=lambda k: (tc[k][0] - TG[0][0]) ** 2 + (tc[k][1] - TG[0][1]) ** 2)[0]; tc = tc[ti:] + tc[:ti]
if (tc[1][0] - TG[1][0]) ** 2 + (tc[1][1] - TG[1][1]) ** 2 > 0.05: tc = [tc[0]] + tc[1:][::-1]
wall('white', tc[0], tc[1], gaps=[(0.385, 0.49), (0.95, 0.99)], w=0.012)                                             # lobby doors; door by the Exhibit Exit
wall('white', tc[1], tc[2], w=0.012); wall('white', tc[2], tc[3], w=0.012); wall('white', tc[3], tc[0], gaps=[(0.0, 0.28)], w=0.012)   # gallery entry doors at the south-west corner
region()

# ================= West side: Loss gallery, its patio alcove, and the stair down from the roof =================
# Loss is a round room. A vestibule on its far side opens onto a small walled patio; beside the patio a long outdoor stair comes
# down from the roof walk to the ground. Read off sheet A201 at small scale, so positions are approximate.
WH = Polygon([(-33.55, -80.40), (-33.55, -80.78), (-33.20, -80.98), (-32.78, -81.76), (-32.40, -81.95), (-31.72, -81.10), (-32.00, -80.60), (-32.45, -80.30)])
prism('concrete', WH.buffer(0.025, join_style=2), Y1 - 0.004, Y1 + 0.002)
LC = (-32.28, -80.98)
ring = Point(LC).buffer(0.42, 48).difference(Point(LC).buffer(0.39, 48))
def gap(ang, half=18):
    a0, a1 = np.radians(ang - half), np.radians(ang + half)
    return Polygon([LC] + [(LC[0] + 0.8 * np.cos(t), LC[1] + 0.8 * np.sin(t)) for t in np.linspace(a0, a1, 8)])
prism('gallery', ring.difference(gap(52)).difference(gap(225)), Y1, Y1 + H)                                          # entry from Memory Train; way out to the vestibule
prism('mass', Polygon([(-32.45, -81.60), (-32.40, -81.95), (-31.72, -81.10)]).intersection(WH), Y1, Y1 + H)
prism('mass', Polygon([(-33.55, -80.40), (-33.52, -80.47), (-32.47, -80.47), (-32.45, -80.30)]), Y1, Y1 + H)
steps('step', (-33.50, -80.62), (-32.55, -80.62), 0.12, 0.36, n=16)                                                 # the roof stair, climbing east
for dz in (-0.135, 0.135): wall('slat', (-33.52, -80.62 + dz), (-32.50, -80.62 + dz), w=0.014, y1=Y1 + 0.36)
# The patio (from the renderings): a long covered deck. A weathered timber wall with a bench runs along the back, a rail lines the
# open edge facing the Badlands, a glass vestibule stands at the gallery end and a timber wall closes the stair end.
PA, PB = np.array([-32.97, -80.80]), np.array([-32.52, -81.45]); _pd = (PB - PA) / np.hypot(*(PB - PA)); _pn = np.array([-0.82, -0.57])    # the deck runs along the building's own west wall and is 8 ft 8 in deep (sheets A100, A201)
prism('deck', Polygon([tuple(PA), tuple(PB), tuple(PB + _pn * 0.25), tuple(PA + _pn * 0.25)]), Y1, Y1 + 0.006)
wall('deck', tuple(PA), tuple(PB), w=0.016)
wall('deck', tuple(PA + _pd * 0.06 + _pn * 0.035), tuple(PB - _pd * 0.04 + _pn * 0.035), w=0.02, y1=Y1 + 0.02)
wall('deck', tuple(PA), tuple(PA + _pn * 0.25), w=0.016)
wall('char', tuple(PA + _pn * 0.25), tuple(PB + _pn * 0.25), w=0.005, y1=Y1 + 0.04)
GLASS.append([tuple(PB + _pn * 0.17), tuple(PB + _pd * 0.17 + _pn * 0.17), tuple(PB + _pd * 0.17)])                # glass vestibule at the gallery end
# The model's outer wall on this side stands some 10 ft beyond the roof outline on sheet A100: it is roof skirt, not a room wall, so
# the Inside view leaves it out and the plan ends at the real building wall.
DROP.append([(-34.80, -80.12), (-34.40, -80.63), (-30.90, -85.10)]); DROP.append([(-34.75, -80.22), (-34.38, -79.98)])
region(WH.buffer(0.02, join_style=2))

# ================= Final Years: the splayed window in the north wall =================
GLASS.append([(-27.62, -83.47), (-27.26, -83.20)])
DROP.append([(-28.60, -84.40), (-28.15, -84.03)])                                                                   # the model puts this window two rooms too far west
wall('slat', (-28.60, -84.40), (-28.15, -84.03), w=0.016, y1=Y1 + 0.36)
region()

out = {'_comment': 'Rooms redrawn from the construction drawings. Built by tools/plan3d/build_plan3d.py; edit there and re-run.', 'glass': [[[round(x, 3), round(z, 3)] for x, z in g] for g in GLASS], 'drop': [[[round(x, 3), round(z, 3)] for x, z in g] for g in DROP], 'regions': REGIONS}
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'plan3d.json')
json.dump(out, open(path, 'w'), separators=(',', ':'))
print(os.path.getsize(path), 'bytes')
