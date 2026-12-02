#!/usr/bin/env python3
"""Build sign.json: the raised lettering on the curved arrival wall beside the drop-off loop.

Run from this folder:  python3 build_sign.py     (needs trimesh, DracoPy, shapely, mapbox-earcut, matplotlib, fonttools, brotli)
Writes ../../sign.json

The wall's outer face is read from the model ('retaining wall'); the letters are laid along it, reading south to north the way
visitors see them from the loop, and stand a little proud of the wall. Letter size is larger than life so it reads on the map.
"""
import json, os, numpy as np, trimesh, mapbox_earcut as earcut
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties
from shapely.geometry import Polygon, MultiPoint, LineString
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = 'https://brand.labs.trlibrary.com/assets/fonts/web/'           # the Library's brand display face, Dharma Gothic E; fetched at build time, never stored here
LINES = [('THEODORE ROOSEVELT PRESIDENTIAL LIBRARY', 0.135, 0.0, 0xe6c18a, 'DharmaGothicE-ExBold', 0.22),      # text, cap height (model units), drop below the first line, colour, font, letter spacing
         ('HAROLD HAMM FAMILY CAMPUS', 0.075, 0.17, 0x3b3029, 'DharmaGothicE-Bold', 0.26)]
import tempfile, urllib.request
Y_MID = 1.70; PROUD = 0.035; CENTRE_Z = -66.45; SHIFT = 0.55   # height of the first line; stand-off; where the text is centred; SHIFT slides it back along the wall so it ends at the nose

s = trimesh.load(os.path.join(HERE, '..', '..', 'TRPL_campus_web.glb'))
T, g = s.graph['retaining wall']; v = trimesh.transformations.transform_points(s.geometry[g].vertices, T)
hull = MultiPoint([(x, z) for x, y, z in v if y > 1.0]).convex_hull
ring = np.array(hull.exterior.coords)
east = [p for p in ring if p[0] > -24.6]                                # the face toward the loop
east = sorted({(round(x, 3), round(z, 3)) for x, z in east}, key=lambda p: -p[1])      # south to north
face = LineString(east)
# smooth resample
S = np.linspace(0, face.length, 200); P = np.array([face.interpolate(t).coords[0] for t in S])
for _ in range(30): P[1:-1] = (P[:-2] + P[1:-1] * 2 + P[2:]) / 4
seg = np.hypot(*np.diff(P, axis=0).T); A = np.r_[0, np.cumsum(seg)]
def at(u):
    i = int(np.clip(np.searchsorted(A, u) - 1, 0, len(P) - 2)); t = (u - A[i]) / seg[i]
    p = P[i] + (P[i + 1] - P[i]) * t; d = (P[i + 1] - P[i]) / seg[i]; n = np.array([-d[1], d[0]])
    if n[0] < 0: n = -n                                                # outward is east
    return p, n
u_mid = A[np.argmin(abs(P[:, 1] - CENTRE_Z))] - SHIFT

def font(name):
    from fontTools.ttLib import TTFont
    d = os.path.join(tempfile.gettempdir(), 'trpl_fonts'); os.makedirs(d, exist_ok=True); otf = os.path.join(d, name + '.otf')
    if not os.path.exists(otf):
        w = os.path.join(d, name + '.woff2'); urllib.request.urlretrieve(FONTS + name + '.woff2', w); t = TTFont(w); t.flavor = None; t.save(otf)
    return FontProperties(fname=otf)
parts = []
def emit(poly, u0, y0, k, pos, idx):
    """One letter polygon (font units) -> front face and sides on the wall."""
    rings = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
    V = np.array([q for r in rings for q in r], float); ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    tri = earcut.triangulate_float64(V, ends)
    def pt(q, off):
        p, n = at(u0 + q[0] * k); p = p + n * off; return [round(float(p[0]), 4), round(float(y0 + q[1] * k), 4), round(float(p[1]), 4)]
    o = len(pos) // 3
    for q in V: pos.extend(pt(q, PROUD))
    idx.extend(int(i) + o for i in tri)
    for r in rings:
        for a, b in zip(r, r[1:] + r[:1]):
            o = len(pos) // 3
            for q, off in ((a, 0.0), (a, PROUD), (b, PROUD), (b, 0.0)): pos.extend(pt(q, off))
            idx.extend([o, o + 1, o + 2, o, o + 2, o + 3])
for text, cap, drop, COLOR, fname, TRACK in LINES:
    fp = font(fname); pos, idx = [], []
    capf = TextPath((0, 0), 'H', size=100, prop=fp).get_extents().height; k = cap / capf
    glyphs, x = [], 0.0
    for ch in text:
        if ch == ' ': x += capf * 0.55; continue
        tp = TextPath((0, 0), ch, size=100, prop=fp); e = tp.get_extents()
        shp = None
        for pg in tp.to_polygons():
            if len(pg) < 4: continue
            q = Polygon(pg).buffer(0); shp = q if shp is None else shp.symmetric_difference(q)
        glyphs.append((shp, x - e.x0)); x += e.width + capf * TRACK
    width = (x - capf * TRACK) * k; u0 = u_mid - width / 2; y0 = Y_MID - drop - cap / 2
    for shp, dx in glyphs:
        for poly in (shp.geoms if hasattr(shp, 'geoms') else [shp]):
            if poly.area < 1: continue
            from shapely.affinity import translate
            emit(translate(poly.simplify(0.6), dx), u0, y0, k, pos, idx)
    parts.append({'color': COLOR, 'pos': pos, 'idx': idx})
    print(text, 'width', round(width, 2), 'of face', round(A[-1], 2))
out = {'_comment': 'Lettering on the arrival wall. Built by tools/sign/build_sign.py.', 'parts': parts}
path = os.path.join(HERE, '..', '..', 'sign.json'); json.dump(out, open(path, 'w'), separators=(',', ':')); print(os.path.getsize(path), 'bytes', sum(len(p['idx']) for p in parts) // 3, 'triangles')
