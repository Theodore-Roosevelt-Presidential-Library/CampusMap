#!/usr/bin/env python3
"""Build directions.json: walking routes from the parking lot (or the drop-off loop) to each interior stop.

Run from this folder:  python3 build_directions.py
Reads  ../../interior.json, ../../heightfield.json, ../interior/web2ft.json, ../interior/route_cm.json
Writes ../../directions.json

Coordinates. Everything is typed in model units (x east, z south). Outdoor waypoints ('m') are read off the campus
model's path meshes and take their height from the terrain. Indoor waypoints ('i') are read off the construction
drawings (sheets A201 and A202 of the conformed set) once those were fitted to the model's shell; they sit on the
floor of their level. The gallery route still comes from the published exhibit map ('w' pixels, via web2ft.json),
moved onto the same frame by FIX. To move a door or a hallway, edit the waypoints in SEGS and re-run.
"""
import json, math, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
FT_PER_UNIT = 34.727           # building scale: sheet A201 fitted to the model's shell
Y_L1, Y_L2 = 1.179, 1.659      # floor heights used by interior.json

# ---- published exhibit map (px) -> model (x, z) ----
W = np.array(json.load(open(os.path.join(HERE, '..', 'interior', 'web2ft.json'))))
A = np.array([[25.720819446257327, 21.20260734259213], [-21.20260734259213, 25.720819446257327]])
T = np.array([2609.6351988962733, 1344.5456666231719])
Ai = np.linalg.inv(A); M = np.vstack([W[0], W[1]]).T; D = np.diag([1, -1])
B = Ai @ D @ M; OFF = Ai @ (D @ W[2] - T)
# The exhibit-map registration above was built on a frame about 6% too large and 2.9 degrees off. FIX (a, b, tx, tz) is the similarity
# that moves that old frame onto sheet A201 as fitted to the model's shell (A100 enclosure workline against the wall and glass meshes).
# interior.json carries the same numbers and the viewer applies them to the interior meshes.
FIX = [0.94275, 0.048045, -5.1089, -2.9672]
def fix(x, z): return (FIX[0] * x - FIX[1] * z + FIX[2], FIX[1] * x + FIX[0] * z + FIX[3])
def web(u, v):
    p = B @ np.array([u, v], float) + OFF
    return fix(float(p[0]), float(p[1]))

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
MOUTH = ('m', -27.75, -74.9, 1.2)       # south end of the Breezeway
FORK = ('m', -26.9, -75.82, 1.2)        # in the Breezeway, before the two entrances
# The two entrance vestibules, corners read off sheet A201: outer face (on the Breezeway) and inner face (into the wing), each a to b.
# Each face has two pairs of doors; the route uses the right-hand pair going in.
VEST = {
  'west-entrance': dict(outer=[(-27.31, -76.20), (-26.93, -76.44)], inner=[(-27.54, -76.56), (-27.17, -76.79)], side=0.75, label='West Wing entrance'),
  'east-entrance': dict(outer=[(-25.73, -76.23), (-25.48, -76.53)], inner=[(-25.39, -75.93), (-25.13, -76.22)], side=0.25, label='East Wing entrance'),
}
def through(v, lead=0.24, tail=0.22):
    """Waypoints through a vestibule: a point outside, the middle of the door pair on each face, a point inside."""
    (oa, ob), (ia, ib), t = v['outer'], v['inner'], v['side']
    o = (oa[0] + (ob[0] - oa[0]) * t, oa[1] + (ob[1] - oa[1]) * t); i = (ia[0] + (ib[0] - ia[0]) * t, ia[1] + (ib[1] - ia[1]) * t)
    dx, dz = i[0] - o[0], i[1] - o[1]; L = math.hypot(dx, dz); dx /= L; dz /= L
    return [('i', o[0] - dx * lead, o[1] - dz * lead), ('i', *o), ('i', *i), ('i', i[0] + dx * tail, i[1] + dz * tail)]
WV, EV = through(VEST['west-entrance']), through(VEST['east-entrance'])
W_IN, E_IN = WV[-1], EV[-1]
S1, S2, S3, S4 = ('i', -27.05, -77.22), ('i', -26.75, -77.6), ('i', -26.5, -77.95), ('i', -26.4, -78.15)      # down the Main Lobby
H1, H2 = ('i', -27.9, -77.08), ('i', -28.35, -77.42)                                                             # Exhibit Entry hall
C1, C2 = ('i', -25.12, -75.22), ('i', -25.6, -74.66)                                                              # Corridor E193, past the classrooms
ST0, ST1 = ('i', -25.09, -75.35), ('i', -25.56, -75.8)                                                           # East Stair A, bottom and top
AUD_TOP = Y_L1 + 0.15                                                                                            # back row of the Auditorium, at the top of the lobby stairs
EL0, EL1 = ('i', -24.47, -76.00), ('i', -24.50, -76.16)                                                          # Elevator EL-1, door and car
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
      pts=[MOUTH, ('m', -27.3, -75.42, 1.2), FORK]),
  # West Wing (rooms and doors from sheet A201)
  'w-door': dict(zone=1, frm='bz', icon='door', step='Go in at the West Wing entrance, on your left, through both sets of doors.',
      pts=[FORK] + WV),
  'lobby-a': dict(zone=1, frm='w-door', icon='right', step='Turn right into the Main Lobby.', pts=[W_IN, S1, S2]),
  'lobby-b': dict(zone=1, frm='lobby-a', pts=[S2, S3]),
  'lobby-c': dict(zone=1, frm='lobby-b', pts=[S3, S4]),
  'eeg': dict(zone=1, frm='lobby-b', pts=[S3, ('i', -26.8, -78.3), ('i', -27.0, -78.6), ('i', -27.35, -78.88)]),
  'store': dict(zone=1, frm='lobby-c', pts=[S4, ('i', -25.9, -78.9), ('i', -25.55, -79.25)]),
  'hall': dict(zone=1, frm='w-door', icon='left', step='Turn left inside the doors and follow the hall toward the galleries.', pts=[W_IN, H1, H2]),
  'orient': dict(zone=1, frm='hall', pts=[H2, ('i', -28.75, -77.72)]),
  'lockers': dict(zone=1, frm='hall', icon='left', step='Take the opening on your left.', pts=[H2, ('i', -28.62, -77.15), ('i', -28.45, -76.85)]),
  'salt': dict(zone=1, frm='w-door', icon='left', step='Turn sharp left inside the doors and follow the windows.',
      pts=[W_IN, ('i', -27.75, -76.62), ('i', -28.1, -76.3), ('i', -28.6, -76.0), ('i', -29.1, -75.9)]),
  # East Wing
  'e-door': dict(zone=1, frm='bz', icon='door', step='Continue through the Breezeway to the East Wing entrance, on your right, and go through both sets of doors.',
      pts=[FORK, ('m', -26.45, -76.12, 1.2), ('m', -26.05, -76.42, Y_L1)] + EV),
  'elobby': dict(zone=1, frm='e-door', pts=[E_IN, ('i', -24.98, -75.85)]),
  'aud': dict(zone=1, frm='e-door', icon='left', step='Turn left in the lobby and climb the stairs beside the elevator. At the top, go through the doors, turn right, and go through the second set.',
      pts=[E_IN, ('i', -24.98, -76.12), ('i', -24.81, -76.272), ('i', -24.553, -76.478, AUD_TOP), ('i', -24.474, -76.541, AUD_TOP), ('i', -24.377, -76.419, AUD_TOP), ('i', -24.313, -76.355, AUD_TOP)]),
  'chall': dict(zone=1, frm='elobby', icon='right', step='Cross the lobby and turn right down the hall.',
      pts=[('i', -24.98, -75.85), ('i', -24.97, -75.62), ('i', -24.98, -75.4), C1]),
  'chall-b': dict(zone=1, frm='chall', pts=[C1, ('i', -25.45, -74.87), C2]),
  'nclass': dict(zone=1, frm='chall-b', pts=[C2, ('i', -25.68, -74.71), ('i', -25.82, -74.86)]),
  'chall2': dict(zone=1, frm='chall-b', pts=[C2, ('i', -25.66, -74.5), ('i', -25.82, -74.38)]),
  'sclass': dict(zone=1, frm='chall2', pts=[('i', -25.82, -74.38), ('i', -25.89, -74.36), ('i', -25.96, -74.433), ('i', -26.1, -74.58)]),
  # Upper floor (sheet A202): East Stair A opens off the hall; Elevator EL-1 is across the lobby.
  'stairs': dict(zone=1, frm='chall', icon='stairs', step='Take the stairs: the door is at the corner where the hall begins, on your right. They turn left partway up to the upper floor.', pts=[C1, ('i', -25.19, -75.10), ('i', -25.245, -75.17), ('i', -25.20, -75.25), ST0]),
  'stairs-up': dict(zone=2, frm='stairs', pts=[ST0 + (Y_L1,), ('i', -25.40, -75.70, Y_L1 + 0.34), ST1 + (Y_L2,)]),
  'recep-s': dict(zone=2, frm='stairs-up', approx=True, pts=[ST1, ('i', -25.45, -75.98), ('i', -25.05, -75.95)]),
  'board-s': dict(zone=2, frm='stairs-up', approx=True, icon='straight', step='At the top, turn left and follow the aisle past the open office to the Executive Board Room.',
      pts=[ST1, ('i', -25.62, -75.62), ('i', -25.95, -75.2), ('i', -26.26, -74.82), ('i', -26.42, -74.79), ('i', -26.42, -74.62)]),
  'elev': dict(zone=1, frm='e-door', icon='elevator', step='Take the elevator, ahead on your left across the lobby, to the upper floor.',
      pts=[E_IN, ('i', -24.9, -76.0), ('i', -24.63, -75.97), EL0]),
  'elev-up': dict(zone=2, frm='elev', pts=[EL0 + (Y_L1,), EL1 + (Y_L2,), EL0 + (Y_L2,)]),
  'recep-e': dict(zone=2, frm='elev-up', approx=True, pts=[EL0, ('i', -24.63, -75.97), ('i', -24.95, -76.0), ('i', -25.05, -75.95)]),
  'board-e': dict(zone=2, frm='elev-up', approx=True, icon='straight', step='From the elevator, cross Reception and follow the aisle past the open office to the Executive Board Room.',
      pts=[EL0, ('i', -24.63, -75.97), ('i', -24.95, -76.0), ('i', -25.4, -75.98), ST1, ('i', -25.62, -75.62), ('i', -25.95, -75.2), ('i', -26.26, -74.82), ('i', -26.42, -74.79), ('i', -26.42, -74.62)]),
}
# ---- destinations: stop id (interior.json) -> last segment and the closing line ----
DEST = {
  'main-lobby': dict(seg='lobby-c', arrive='This is the Main Lobby. Tickets and admissions are at the desk on your left.'),
  'exhibit-event-gallery': dict(seg='eeg', arrive='Past the ticket desk, the Exhibit & Event Gallery is on your left.'),
  'museum-store': dict(seg='store', arrive='The Museum Store is at the far end of the lobby.'),
  'orientation': dict(seg='orient', arrive='Orientation is at the end of the hall, where the galleries begin.'),
  'lockers': dict(seg='lockers', arrive='The lockers are here, with restrooms alongside.'),
  'salt-scoria': dict(seg='salt', arrive='Salt+Scoria is ahead, at the end of the wing.'),
  'east-wing-lobby': dict(seg='elobby', arrive='This is the East Wing Lobby.'),
  'auditorium': dict(seg='aud', arrive='You are in the Auditorium, at the top of the seating. The stage and the window to the Badlands are below you.'),
  'north-classroom': dict(seg='nclass', arrive='The North Classroom is on your right, past the stair door.'),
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
    elif p[0] == 'i':
        x, z = p[1], p[2]; y = p[3] if len(p) > 3 else (Y_L2 if zone == 2 else Y_L1)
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
route = [fix(*p) for p in json.load(open(os.path.join(HERE, '..', 'interior', 'route_cm.json')))]
route = resample(chaikin(rdp([(x, Y_L1, z) for x, z in route], 0.035), 2), 0.08)
# The traced route ends by cutting through the Museum Store. Visitors actually leave the last gallery (The People's Library) by the
# Exhibit Exit, between the two rammed-earth walls, into the Main Lobby (sheet A201).
_last = next(s for s in interior['stops'] if s.get('label') == '28'); _lx, _, _lz = map(float, _last['position'].split())
_cut = min(range(len(route)), key=lambda i: (route[i][0] - _lx) ** 2 + (route[i][2] - _lz) ** 2)
route = route[:_cut + 1] + resample(chaikin([route[_cut]] + [(x, Y_L1, z) for x, z in [(-25.75, -80.45), (-25.66, -80.08), (-25.95, -79.75), (-26.08, -79.35), (-26.12, -78.95), (-26.2, -78.6)]], 2), 0.08)[1:]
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

# ---- doorways drawn on the map ----
# Vestibules carry their four corners. Other doors: centre, the direction of travel through them (or a segment to take it from), width in feet.
DOORS = [
  dict(id='north-classroom', at=(-25.68, -74.71), dir=(-0.73, -0.68), ft=6, level=1),
  dict(id='south-classroom', at=(-25.96, -74.433), dir=(-0.68, -0.73), ft=4, level=1),
  dict(id='elevator', at=(-24.43, -76.065), dir=(0.45, 0.89), ft=4, level=1),
  dict(id='elevator-upper', at=(-24.43, -76.065), dir=(0.45, 0.89), ft=4, level=2),
  dict(id='board-room-door', at=(-26.42, -74.79), dir=(-0.65, 0.76), ft=6, level=2),
  dict(id='exhibit-event-gallery', at=(-27.0, -78.6), dir=(-0.55, -0.83), ft=8, level=1),
  dict(id='east-stair', at=(-25.24, -75.165), dir=(-0.5, -0.86), ft=4, level=1),
  dict(id='auditorium-west', at=(-24.553, -76.478), dir=(0.781, -0.625), ft=6, level=1, y=AUD_TOP),
  dict(id='auditorium-west-2', at=(-24.377, -76.419), dir=(0.625, 0.781), ft=6, level=1, y=AUD_TOP),
  dict(id='auditorium-south', at=(-23.92, -75.687), dir=(0.781, -0.625), ft=6, level=1, y=AUD_TOP),
  dict(id='auditorium-south-2', at=(-23.94, -75.872), dir=(0.625, 0.781), ft=6, level=1, y=AUD_TOP),
  dict(id='exhibit-exit', at=(-25.63, -80.06), dir=(-0.74, 0.67), ft=8, level=1),
  dict(id='prefunction-door', at=(-24.364, -77.56), dir=(0.773, 0.634), ft=6, level=1),
  dict(id='auditorium-north', at=(-24.10, -77.107), dir=(0.543, 0.84), ft=6, level=1),
]
r3 = lambda p: [round(p[0], 3), round(p[1], 3)]
doors = [dict(id=k, kind='vestibule', level=1, label=v['label'], y=Y_L1, outer=[r3(p) for p in v['outer']], inner=[r3(p) for p in v['inner']]) for k, v in VEST.items()]
for d in DOORS:
    x, z = d['at']; tx, tz = d['dir']; L = math.hypot(tx, tz) or 1; tx /= L; tz /= L; h = d['ft'] / FT_PER_UNIT / 2
    doors.append(dict(id=d['id'], level=d['level'], y=round(d.get('y', Y_L2 if d['level'] == 2 else Y_L1), 3), double=d['ft'] >= 6,
                      a=[round(x - tz * h, 3), round(z + tx * h, 3)], b=[round(x + tz * h, 3), round(z - tx * h, 3)]))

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
