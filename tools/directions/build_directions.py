#!/usr/bin/env python3
"""Build directions.json: walking routes from the parking lot (or the drop-off loop) to each interior stop.

Run from this folder:  python3 build_directions.py
Reads  ../../interior.json, ../../heightfield.json, ../interior/web2ft.json, ../interior/route_cm.json
Writes ../../directions.json

Coordinates. Outdoor waypoints are typed in model units (x, z), read off the campus model's path meshes.
Indoor waypoints are typed in pixels of the published exhibit map (trlibrary.com/visit/maps, 1767 px wide),
the same frame tools/interior uses, and converted with web2ft.json and the feet-to-model transform in
tools/interior/common.py. To move a door or a hallway, edit the waypoints in SEGS and re-run.
"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
FT_PER_UNIT = 33.3333          # building scale from the BIM registration (tools/interior/common.py)
Y_L1, Y_L2 = 1.179, 1.659      # floor heights used by interior.json

# ---- published exhibit map (px) -> model (x, z) ----
W = np.array(json.load(open(os.path.join(HERE, '..', 'interior', 'web2ft.json'))))
A = np.array([[25.720819446257327, 21.20260734259213], [-21.20260734259213, 25.720819446257327]])
T = np.array([2609.6351988962733, 1344.5456666231719])
Ai = np.linalg.inv(A); M = np.vstack([W[0], W[1]]).T; D = np.diag([1, -1])
B = Ai @ D @ M; OFF = Ai @ (D @ W[2] - T)
def web(u, v):
    p = B @ np.array([u, v], float) + OFF
    return (float(p[0]), float(p[1]))

HF = json.load(open(os.path.join(ROOT, 'heightfield.json')))
def h_at(x, z):
    i = round((x - HF['x0']) / HF['step']); j = round((z - HF['z0']) / HF['step'])
    if i < 0 or i >= HF['nx'] or j < 0 or j >= HF['nz']: return None
    return HF['h'][j * HF['nx'] + i]

# ---- segments -------------------------------------------------------------------------------------
# zone: 0 outside, 1 inside on the main floor (the roof lifts), 2 inside on the upper floor.
# 'from' is the segment walked before this one; a dict picks by option (start: lot|drop, level: stairs|elevator).
# 'step' starts a new line in the written directions; segments without one continue the previous step.
# pts: ('m', x, z) model units, ('w', u, v) exhibit-map pixels; an optional 4th value overrides the height.
J = ('m', -23.0, -68.1)                 # where the lot path and the drop-off loop meet the walk to the Library
MOUTH = ('m', -27.75, -74.9, 1.2)              # south end of the Breezeway
FORK = ('m', -27.15, -75.42, 1.2)       # in the Breezeway, before the two entrances
W_IN, E_IN = ('w', 1012, 706), ('w', 1280, 580)
SEGS = {
  'lot': dict(zone=0, icon='parking', step='Start in the main parking lot and take the path at the corner nearest the Library, by the bike rack.',
      pts=[('m', -20.6, -53.6), ('m', -21.6, -55.2), ('m', -23.0, -56.2), ('m', -24.35, -56.9), ('m', -24.7, -58.0), ('m', -25.05, -59.0),
           ('m', -25.35, -60.0), ('m', -25.5, -60.8)]),
  'lot2': dict(zone=0, frm='lot', icon='walk', step='At the Trailhead & Swings, where the path meets the Boardwalk, bear right and follow the timber wall.',
      pts=[('m', -25.5, -60.8), ('m', -25.35, -61.5), ('m', -24.85, -62.1), ('m', -24.3, -62.9), ('m', -23.8, -63.8), ('m', -23.35, -64.6),
           ('m', -22.95, -65.4), ('m', -22.6, -66.2), ('m', -22.4, -66.9), ('m', -22.55, -67.6), J]),
  'drop': dict(zone=0, icon='dropoff', step='Start at the drop-off loop, where the bus loop, EV parking and ADA accessible parking are.',
      pts=[('m', -21.9, -66.9), ('m', -22.5, -67.6), J]),
  'walk': dict(zone=0, frm={'lot': 'lot2', 'drop': 'drop'}, icon='walk', step='Follow the walk up to the Library, with the Rock Garden on your right.',
      pts=[J, ('m', -24.2, -69.25), ('m', -25.5, -70.45), ('m', -26.7, -71.6), ('m', -27.45, -72.5), MOUTH]),
  'bz': dict(zone=1, frm='walk', icon='walk', step='Walk into the Breezeway, the open-air passage between the two wings.',
      pts=[MOUTH, FORK]),
  # West Wing
  'w-door': dict(zone=1, frm='bz', icon='door', step='Go in at the West Wing entrance, on your left.',
      pts=[FORK, ('m', -27.02, -75.89, Y_L1), ('m', -27.10, -75.99, Y_L1), ('m', -27.36, -76.30, Y_L1), ('m', -27.55, -76.53, Y_L1), W_IN]),
  'lobby-a': dict(zone=1, frm='w-door', icon='right', step='Turn right into the Main Lobby.',
      pts=[W_IN, ('w', 1000, 680), ('w', 1000, 640), ('w', 1005, 575)]),
  'lobby-b': dict(zone=1, frm='lobby-a', pts=[('w', 1005, 575), ('w', 1010, 495)]),
  'lobby-c': dict(zone=1, frm='lobby-b', pts=[('w', 1010, 495), ('w', 1010, 448)]),
  'eeg': dict(zone=1, frm='lobby-b', pts=[('w', 1010, 495), ('w', 905, 495), ('w', 835, 480)]),
  'store': dict(zone=1, frm='lobby-c', pts=[('w', 1010, 448), ('w', 1018, 380), ('w', 1028, 320), ('w', 1032, 290)]),
  'hall': dict(zone=1, frm='w-door', icon='straight', step='Go straight ahead from the doors, along the hall.',
      pts=[W_IN, ('w', 960, 722), ('w', 861, 727)]),
  'orient': dict(zone=1, frm='hall', pts=[('w', 861, 727), ('w', 823, 727)]),
  'lockers': dict(zone=1, frm='hall', icon='left', step='Take the opening on your left.',
      pts=[('w', 861, 727), ('w', 861, 768), ('w', 905, 790)]),
  'salt': dict(zone=1, frm='w-door', icon='left', step='Turn left inside the doors and follow the hall.',
      pts=[W_IN, ('w', 1008, 750), ('w', 1000, 807), ('w', 987, 873), ('w', 960, 915), ('w', 935, 925)]),
  # East Wing
  'e-door': dict(zone=1, frm='bz', icon='door', step='Continue through the Breezeway to the East Wing entrance, on your right.',
      pts=[FORK, ('w', 1160, 700), ('w', 1168, 610), ('w', 1195, 580), ('w', 1240, 578), E_IN]),
  'elobby': dict(zone=1, frm='e-door', pts=[E_IN, ('w', 1337, 581)]),
  'aud': dict(zone=1, frm='elobby', pts=[('w', 1337, 581), ('w', 1368, 566)]),
  'chall': dict(zone=1, frm='elobby', icon='right', step='Cross the lobby and turn right down the hall.',
      pts=[('w', 1337, 581), ('w', 1358, 594), ('w', 1358, 640), ('w', 1358, 718)]),
  'nclass': dict(zone=1, frm='chall', pts=[('w', 1358, 718), ('w', 1345, 722), ('w', 1318, 720)]),
  'chall2': dict(zone=1, frm='chall', pts=[('w', 1358, 718), ('w', 1358, 792)]),
  'sclass': dict(zone=1, frm='chall2', pts=[('w', 1358, 792), ('w', 1345, 796), ('w', 1318, 798)]),
  # Upper floor. The stair position comes from the upper-floor marker in interior.json (sheet A202).
  'stairs': dict(zone=1, frm='e-door', icon='stairs', step='Take the stairs just inside the doors, on your right, to the upper floor.',
      pts=[E_IN, ('w', 1290, 604)]),
  'stairs-up': dict(zone=2, frm='stairs', pts=[('w', 1290, 604, Y_L1), ('w', 1310, 634, Y_L2)]),
  'recep-s': dict(zone=2, frm='stairs-up', pts=[('w', 1310, 634), ('w', 1312, 600), ('w', 1290, 570), ('w', 1283, 532)]),
  'board-s': dict(zone=2, frm='stairs-up', approx=True, icon='straight', step='At the top, follow the hall to the Executive Board Room.',
      pts=[('w', 1310, 634), ('w', 1312, 790), ('w', 1309, 837)]),
  'elev': dict(zone=1, frm='e-door', icon='elevator', step='Take the elevator, on the left side of the lobby, to the upper floor.',
      pts=[E_IN, ('w', 1318, 572), ('w', 1324, 545), ('w', 1325, 512)]),
  'elev-up': dict(zone=2, frm='elev', pts=[('w', 1325, 512, Y_L1), ('w', 1356, 516, Y_L2), ('w', 1356, 548)]),
  'recep-e': dict(zone=2, frm='elev-up', pts=[('w', 1356, 548), ('w', 1320, 545), ('w', 1283, 532)]),
  'board-e': dict(zone=2, frm='elev-up', approx=True, icon='straight', step='From the elevator, follow the hall to the Executive Board Room.',
      pts=[('w', 1356, 548), ('w', 1340, 600), ('w', 1318, 640), ('w', 1312, 790), ('w', 1309, 837)]),
}
# ---- destinations: stop id (interior.json) -> last segment and the closing line ----
DEST = {
  'main-lobby': dict(seg='lobby-c', arrive='This is the Main Lobby. Tickets and admissions are at the desk on your left.'),
  'exhibit-event-gallery': dict(seg='eeg', arrive='Past the ticket desk, the Exhibit & Event Gallery is on your left.'),
  'museum-store': dict(seg='store', arrive='The Museum Store is at the far end of the lobby.'),
  'orientation': dict(seg='orient', arrive='Orientation is at the end of the hall, where the galleries begin.'),
  'lockers': dict(seg='lockers', arrive='The lockers are here, with restrooms alongside.'),
  'salt-scoria': dict(seg='salt', arrive='Salt+Scoria is at the end of the hall.'),
  'east-wing-lobby': dict(seg='elobby', arrive='This is the East Wing Lobby.'),
  'auditorium': dict(seg='aud', arrive='The Auditorium is on your left, off the East Wing Lobby. Accessible seating is marked on the map.'),
  'north-classroom': dict(seg='nclass', arrive='The North Classroom is the first room on your right.'),
  'south-classroom': dict(seg='sclass', arrive='The South Classroom is at the end of the hall, on your right.'),
  'upper-reception': dict(seg={'stairs': 'recep-s', 'elevator': 'recep-e'}, arrive='This is the Upper Floor Reception.'),
  'board-room': dict(seg={'stairs': 'board-s', 'elevator': 'board-e'}, arrive='This is the Executive Board Room.'),
}
ALIASES = {'barry-auditorium': 'auditorium', 'store': 'museum-store', 'restaurant': 'salt-scoria', 'lobby': 'main-lobby'}

# ---- geometry helpers ----
def chaikin(P, n=1):
    for _ in range(n):
        if len(P) < 3: return P
        Q = [P[0]]
        for a, b in zip(P[:-1], P[1:]):
            Q.append(tuple(0.75 * a[k] + 0.25 * b[k] for k in range(3))); Q.append(tuple(0.25 * a[k] + 0.75 * b[k] for k in range(3)))
        Q.append(P[-1]); P = Q
    return P
def resample(P, step):
    out = [P[0]]
    for a, b in zip(P[:-1], P[1:]):
        d = math.dist(a, b); n = max(1, int(math.ceil(d / step)))
        for i in range(1, n + 1): out.append(tuple(a[k] + (b[k] - a[k]) * i / n for k in range(3)))
    return out
def rdp(P, eps):
    # Douglas-Peucker in plan: drops the stair-step jitter the traced route carries
    if len(P) < 3: return P
    a, b = np.array(P[0])[[0, 2]], np.array(P[-1])[[0, 2]]; ab = b - a; L = np.hypot(*ab) or 1e-9
    d = [abs((p[0] - a[0]) * ab[1] - (p[2] - a[1]) * ab[0]) / L if L > 1e-8 else math.hypot(p[0] - a[0], p[2] - a[1]) for p in P[1:-1]]
    i = int(np.argmax(d)) + 1
    if d[i - 1] <= eps: return [P[0], P[-1]]
    return rdp(P[:i + 1], eps)[:-1] + rdp(P[i:], eps)
def length(P): return sum(math.dist(a, b) for a, b in zip(P[:-1], P[1:]))
def xyz(p, zone):
    if p[0] == 'm':
        x, z = p[1], p[2]; h = h_at(x, z)
        y = p[3] if len(p) > 3 else min(1.16, max(1.10, h if h is not None else 1.15)) + 0.04
    else:
        x, z = web(p[1], p[2]); y = p[3] if len(p) > 3 else (Y_L2 if zone == 2 else Y_L1)
    return (x, y, z)

interior = json.load(open(os.path.join(ROOT, 'interior.json')))
stops = {s['id']: s for s in interior['stops']}

segs = {}
for k, s in SEGS.items():
    P = [xyz(p, s['zone']) for p in s['pts']]
    if k not in ('stairs-up', 'elev-up'): P = chaikin(P, 2 if s['zone'] == 0 else 1)
    P = resample(P, 0.25 if s['zone'] == 0 else 0.08)
    segs[k] = dict(zone=s['zone'], path=P)
    for f in ('icon', 'step', 'approx'):
        if s.get(f): segs[k][f] = s[f]
    if s.get('frm'): segs[k]['from'] = s['frm']

# ---- galleries: follow the recommended route (tools/interior/route_cm.json) from Orientation, in order ----
route = [tuple(p) for p in json.load(open(os.path.join(HERE, '..', 'interior', 'route_cm.json')))]
route = resample(chaikin(rdp([(x, Y_L1, z) for x, z in route], 0.035), 2), 0.08)
order = [s for s in interior['stops'] if s['kind'] in ('gallery', 'narrative')]
SEQ = ['1', '2', '3', 'A', '4', '5', '6', '7', '8', 'B', '9', '10', '11', '12', '13', '14', '15', '16', 'C', '17', '18', '19', '20', '21',
       '22', '23', 'D', '24', '25', '26', '27', '28']        # walking order, from tools/interior/route.py
by_label = {s['label']: s for s in order}
prev_i, prev_seg = 0, 'g-start'
o_end = segs['orient']['path'][-1]
segs['g-start'] = dict(zone=1, path=resample([o_end, route[0]], 0.08), **{'from': 'orient'}, icon='straight',
                       step='Enter the galleries at Orientation.')
for lab in SEQ:
    s = by_label[lab]; x, _, z = map(float, s['position'].split())
    best = min(range(prev_i, len(route)), key=lambda i: (route[i][0] - x) ** 2 + (route[i][2] - z) ** 2 + (0 if i - prev_i < 600 else 1e9))
    best = max(best, prev_i + 1)
    key = 'g-' + s['id']
    segs[key] = dict(zone=1, path=route[prev_i:best + 1], **{'from': prev_seg})
    kind = 'Gallery ' + lab if s['kind'] == 'gallery' else 'Narrative Gallery ' + lab
    DEST[s['id']] = dict(seg=key, follow=f'Enter the galleries at Orientation and follow the recommended route to {kind}, {s["title"]}.',
                         arrive=f'This is {s["title"]}, {kind} on the exhibit map.')
    prev_i, prev_seg = best, key

for k, v in segs.items():
    v['ft'] = round(length(v['path']) * FT_PER_UNIT)
    v['path'] = [[round(c, 3) for c in p] for p in v['path']]

# ---- doorways drawn on the map: centre, the segment whose direction the opening faces, width in feet ----
# The two entrances sit where the route crosses the glass wall of the campus model, which is a few feet off the exhibit map's vestibules.
DOORS = [
  # West: on the model's glass wall, square to it (the wall runs about 40 degrees off the axes). East: the vestibule as the exhibit map draws it.
  dict(id='west-entrance', at=('m', -27.36, -76.30), dir=(-0.64, -0.77), ft=10, vestibule=13, level=1, label='West Wing entrance'),
  dict(id='east-entrance', at=('w', 1269, 579), seg='e-door', ft=10, vestibule=15, level=1, label='East Wing entrance'),
  dict(id='north-classroom', at=('w', 1343, 722), seg='nclass', ft=4, level=1),
  dict(id='south-classroom', at=('w', 1343, 796), seg='sclass', ft=4, level=1),
  dict(id='exhibit-event-gallery', at=('w', 905, 495), seg='eeg', ft=12, level=1),
  dict(id='elevator', at=('w', 1325, 524), seg='elev', ft=4, level=1),
]
doors = []
for d in DOORS:
    x, y, z = xyz(d['at'] if len(d['at']) > 3 else d['at'] + (Y_L1,), 1)
    if d.get('dir'): tx, tz = d['dir']
    else:
        P = segs[d['seg']]['path']; i = min(range(len(P)), key=lambda k: (P[k][0] - x) ** 2 + (P[k][2] - z) ** 2); a, b = P[max(0, i - 2)], P[min(len(P) - 1, i + 2)]
        tx, tz = b[0] - a[0], b[2] - a[2]
    L = math.hypot(tx, tz) or 1; tx /= L; tz /= L; h = d['ft'] / FT_PER_UNIT / 2
    jamb = lambda cx, cz: dict(a=[round(cx - tz * h, 3), round(cz + tx * h, 3)], b=[round(cx + tz * h, 3), round(cz - tx * h, 3)])
    e = dict(id=d['id'], level=d['level'], label=d.get('label'), y=Y_L1, double=d['ft'] >= 8, **jamb(x, z))
    if d.get('vestibule'):                      # a glass box outside the inner doors, with a second pair of doors on its outer face
        dep = d['vestibule'] / FT_PER_UNIT; o = jamb(x - tx * dep, z - tz * dep); e['outer'] = o
        e['glass'] = [[e['a'], o['a']], [e['b'], o['b']]]
    doors.append(e)

# ---- public floor, shrunk a little: the viewer drops any piece of the building shell that lands inside a room ----
from shapely.geometry import Polygon
from shapely.ops import unary_union
polys = json.load(open(os.path.join(HERE, '..', 'interior', 'interior_polys.json')))['L1']['floor']
core = unary_union([Polygon(p[0]).buffer(0) for p in polys]).buffer(-0.14).simplify(0.03)
core = [[[round(x, 3), round(z, 3)] for x, z in g.exterior.coords] for g in (core.geoms if hasattr(core, 'geoms') else [core]) if g.area > 0.05]

missing = [s['id'] for s in interior['stops'] if s['id'] not in DEST]
assert not missing, missing
out = {
  '_comment': 'Walking directions for the campus map. Built by tools/directions/build_directions.py; edit the waypoints there and re-run. '
              'A route is the chain of segments found by following "from" back from the destination\'s segment. zone: 0 outside, 1 main floor, 2 upper floor.',
  'ftPerUnit': FT_PER_UNIT,
  'starts': {'lot': {'title': 'Parking lot', 'long': 'Main parking lot'},
             'drop': {'title': 'Drop-off loop', 'long': 'Drop-off loop', 'note': 'Bus loop, drop-off, EV parking and ADA accessible parking'}},
  'levels': {'stairs': {'title': 'Stairs'}, 'elevator': {'title': 'Elevator'}},
  'aliases': ALIASES,
  'destinations': DEST,
  'doors': doors,
  'floorCore': core,
  'exhibitRoute': [[round(c, 3) for c in p] for p in route[::2]],
  'segments': segs,
}
json.dump(out, open(os.path.join(ROOT, 'directions.json'), 'w'), separators=(',', ':'))
print('segments', len(segs), 'destinations', len(DEST), 'bytes', os.path.getsize(os.path.join(ROOT, 'directions.json')))
def chain(dest, start='lot', level='stairs'):
    k = DEST[dest]['seg']; k = k[level] if isinstance(k, dict) else k; c = []
    while k:
        c.append(k); f = segs[k].get('from'); k = (f.get(start) or f.get(level)) if isinstance(f, dict) else f
    return c[::-1]
for d in ('auditorium', 'main-lobby', 'board-room', 'in-the-arena', 'peoples-library'):
    for st in ('lot', 'drop'):
        c = chain(d, st); print(' ', d, st, sum(segs[k]['ft'] for k in c), 'ft', '>'.join(c) if len(c) < 12 else len(c))
