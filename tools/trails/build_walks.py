"""Centre lines for the campus walks that can be previewed (the boardwalk and the green-roof walking path).
Reads the model meshes dumped by dump_meshes.mjs (dump.json + dump.bin), thins each path's footprint to a centre line,
and writes them into trails.json as "walks".   usage: python build_walks.py dump.json dump.bin campus_fit.json trails.json"""
import json, sys, numpy as np, cv2
from collections import deque
from scipy.spatial import cKDTree
from scipy.ndimage import uniform_filter1d
dj, db, gj, tj = sys.argv[1:5]
d = json.load(open(dj)); b = open(db, 'rb').read(); S = json.load(open(gj))['scale_m_per_unit']   # campus_fit.json: the built campus is at its own scale in the model
def mesh(name, material=None):
    out = []
    for e in d:
        if e['node'] == name and (material is None or e.get('material') == material):
            out.append((np.frombuffer(b, np.float32, e['nv']*3, e['voff']).reshape(-1, 3), np.frombuffer(b, np.uint32, e['ni'], e['ioff']).reshape(-1, 3)))
    return out
def centreline(parts, res):
    V = np.vstack([p[0] for p in parts]); x0, z0 = V[:,0].min()-1, V[:,2].min()-1
    img = np.zeros((int((V[:,2].max()+1-z0)/res)+1, int((V[:,0].max()+1-x0)/res)+1), np.uint8)
    for v, i in parts: cv2.fillPoly(img, list(np.c_[(v[:,0]-x0)/res, (v[:,2]-z0)/res][i].astype(np.int32)), 255)
    img = cv2.morphologyEx(img, cv2.MORPH_CLOSE, np.ones((5,5), np.uint8))
    sk = cv2.ximgproc.thinning(img) > 0
    pts = set(map(tuple, np.argwhere(sk)))
    def bfs(src):
        dist = {src: 0}; prev = {}; q = deque([src]); last = src
        while q:
            p = q.popleft(); last = p
            for dz in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    n = (p[0]+dz, p[1]+dx)
                    if n in pts and n not in dist: dist[n] = dist[p]+1; prev[n] = p; q.append(n)
        return last, prev
    a, _ = bfs(next(iter(pts))); e, prev = bfs(a)           # two sweeps: the two ends of the line
    path = [e]
    while path[-1] != a: path.append(prev[path[-1]])
    P = np.array(path, float)[:, ::-1]*res + [x0, z0]
    k = max(3, int(0.6/res)) | 1
    P = np.c_[uniform_filter1d(P[:,0], k, mode='nearest'), uniform_filter1d(P[:,1], k, mode='nearest')]
    dd = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; t = np.arange(0, dd[-1], 0.25)
    P = np.c_[np.interp(t, dd, P[:,0]), np.interp(t, dd, P[:,1])]
    _, j = cKDTree(V[:, [0,2]]).query(P, k=4); y = uniform_filter1d(V[j, 1].max(axis=1), 9, mode='nearest')
    return P, y
WALKS = [('boardwalk', 'The Boardwalk', 'Boardwalk', 'boardwalk', mesh('boardwalk-wood'), 0.03, False),
         ('green-roof-path', 'Green Roof Walking Path', 'Rooftop path', 'green-roof-path', mesh('roof_path2'), 0.015, True)]
out = []
for wid, title, typ, poi, parts, res, uphill in WALKS:
    P, y = centreline(parts, res)
    if uphill and y[0] > y[-1]: P, y = P[::-1], y[::-1]     # start at the bottom of the roof
    L = np.hypot(*np.diff(P, axis=0).T).sum()*S*3.28084
    out.append({'id': wid, 'title': title, 'type': typ, 'kind': 'walk', 'poi': poi, 'lengthFt': int(round(L/10)*10), 'cameraRadius': 5,
                'path': np.round(np.c_[P[:,0], y+0.03, P[:,1]], 2).tolist()})
    print(wid, len(P), 'pts', out[-1]['lengthFt'], 'ft', 'y', y.min().round(2), y.max().round(2))
T = json.load(open(tj)); T['walks'] = out; json.dump(T, open(tj, 'w'), separators=(',', ':'))
