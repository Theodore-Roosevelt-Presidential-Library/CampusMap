"""Trails + terrain extension geometry for the campus model.
Inputs (work dir): land_v.npy (LAND mesh world vertices), dem1m.tif + dem1m.txt (USGS 3DEP 1 m, EPSG:26913),
georef.json (model<->UTM fit), pdf2utm.json (trail plan PDF<->UTM fit), the trail plan PDF, old heightfield.json.
Outputs: geom.json (+ geom.bin) for add_to_glb.mjs, trails.json and heightfield.json for the viewer."""
import json, sys, numpy as np, tifffile, pymupdf, cv2
from scipy import ndimage as ndi
from scipy.interpolate import LinearNDInterpolator
PDF, OLD_HF, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
g = json.load(open('georef.json')); G = np.array(json.load(open('pdf2utm.json')))
S, TH, TE, TN, VS, DZ = g['s'], g['th'], g['tE'], g['tN'], g['vs'], g['dz']
c, s = np.cos(TH), np.sin(TH)
def model2utm(X, Z): return TE + S*(c*X - s*Z), TN + S*(-s*X - c*Z)
def utm2model(E, N):
    a = (np.asarray(E)-TE)/S; b = (np.asarray(N)-TN)/S; return c*a - s*b, -s*a - c*b
def pdf2model_terrain(x, y):   # PyMuPDF page coords (y down) -> model, through the lidar/terrain fit
    x = np.asarray(x, float); yy = 1728 - np.asarray(y, float)
    return utm2model(G[0,0]*x + G[0,1]*yy + G[0,2], G[1,0]*x + G[1,1]*yy + G[1,2])
# The model's built campus (boardwalk, building, drives) is about 5% larger than its terrain and slightly offset, so one fit
# cannot serve both. fit_campus.py fits the plan's site line work to the model's campus; trails use that fit on campus and the
# terrain fit out on the buttes, blended over ~75 m so the lines stay continuous.
CF = json.load(open('campus_fit.json')); CC0 = np.array(CF['c0']); CK, CA, CTX, CTY = CF['q']; CORE = np.array(CF['core'], np.float32)
def pdf2model(x, y):
    x = np.atleast_1d(np.asarray(x, float)); y = np.atleast_1d(np.asarray(y, float))
    Xt, Zt = pdf2model_terrain(x, y)
    d = np.c_[x, y] - CC0 - [CTX, CTY]; ca, sa = np.cos(-CA), np.sin(-CA)
    px = CC0[0] + (ca*d[:,0] - sa*d[:,1])/CK; py = CC0[1] + (sa*d[:,0] + ca*d[:,1])/CK
    Xc, Zc = pdf2model_terrain(px, py)
    dist = np.array([-cv2.pointPolygonTest(CORE, (float(a_), float(b_)), True) for a_, b_ in zip(x, y)])   # pt outside the campus core
    t = np.clip(1 - dist/90.0, 0, 1); w = t*t*(3 - 2*t)
    return Xt + w*(Xc - Xt), Zt + w*(Zc - Zt)

# ---------- unified height surface on a fine grid ----------
X0, X1, Z0, Z1, H = -96.6, 102.0, -150.0, -23.3, 0.1
nx, nz = int(round((X1-X0)/H))+1, int(round((Z1-Z0)/H))+1
gx, gz = X0 + H*np.arange(nx), Z0 + H*np.arange(nz); GX, GZ = np.meshgrid(gx, gz)
v = np.load('land_v.npy')
bx0, by0, bx1, by1 = map(float, open('dem1m.txt').read().split())
dem = tifffile.imread('dem1m.tif').astype(np.float64)
E, N = model2utm(GX, GZ)
Yd = (ndi.map_coordinates(dem, [(by1-N)-0.5, (E-bx0)-0.5], order=1, mode='nearest') - DZ)/VS
occ = np.zeros((nz, nx), np.uint8)
ix = np.round((v[:,0]-X0)/H).astype(int); iz = np.round((v[:,2]-Z0)/H).astype(int)
ok = (ix>=0)&(ix<nx)&(iz>=0)&(iz<nz); occ[iz[ok], ix[ok]] = 1
mask = cv2.morphologyEx(occ, cv2.MORPH_CLOSE, np.ones((9,9), np.uint8))
mask = ndi.binary_fill_holes(mask); mask = ndi.binary_erosion(mask, iterations=2)   # stay just inside the mesh edge
Ym = LinearNDInterpolator(v[:, [0,2]], v[:,1])(GX, GZ)
mask &= ~np.isnan(Ym); Ym = np.where(mask, Ym, 0)
R = np.where(mask, Yd - Ym, 0.0)                        # lidar minus model on the existing terrain
w = ndi.gaussian_filter(mask.astype(float), 4); Rs = ndi.gaussian_filter(R, 4)/np.maximum(w, 1e-6)
dist, (jz, jx) = ndi.distance_transform_edt(~mask, return_indices=True)
Rnear = Rs[jz, jx]; D = 30.0/S/H                          # blend the seam mismatch out over ~30 m
Yext = Yd - Rnear*np.exp(-dist/D)
Yu = np.where(mask, Ym, Yext)                           # unified surface
def hgt(X, Z, A=Yu):
    r = ndi.map_coordinates(A, [(np.atleast_1d(Z)-Z0)/H, (np.atleast_1d(X)-X0)/H], order=1, mode='nearest')
    return r if np.ndim(X) else float(r[0])
print('grid', nx, nz, 'land cells', mask.mean().round(3), 'seam mismatch (m) median', np.median(abs(R[mask & (ndi.distance_transform_edt(mask) < 3)]))*VS)

# ---------- terrain extension mesh ----------
K = 3; cs = H*K                                           # 0.3 model units (~2.8 m)
sub = (slice(0, nz, K), slice(0, nx, K))
inner = ndi.binary_erosion(mask, iterations=5)[sub]      # overlap ~5 fine cells under the existing terrain edge
Ysub = np.where(mask[sub], Ym[sub] - 0.03, Yext[sub]); keep = ~inner
mz, mx = Ysub.shape; idx = -np.ones((mz, mx), int); idx[keep] = np.arange(keep.sum())
PX, PZ = GX[sub][keep], GZ[sub][keep]
ext_pos = np.c_[PX, Ysub[keep], PZ].astype(np.float32)
dYdz, dYdx = np.gradient(ndi.gaussian_filter(Yu, 1.0), H)
nrm = np.dstack([-dYdx, np.ones_like(Yu), -dYdz]); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
ext_nor = nrm[sub][keep].astype(np.float32)
a, b, c_, d = idx[:-1,:-1], idx[:-1,1:], idx[1:,:-1], idx[1:,1:]
q = (a>=0)&(b>=0)&(c_>=0)&(d>=0)
ext_idx = np.r_[np.c_[a[q], c_[q], b[q]], np.c_[b[q], c_[q], d[q]]].astype(np.uint32).ravel()
print('extension verts', len(ext_pos), 'tris', len(ext_idx)//3)

# ---------- trail lines from the plan PDF ----------
page = pymupdf.open(PDF)[0]
def bez(p0, p1, p2, p3, n=10):
    t = np.linspace(0, 1, n)[:, None]; return (1-t)**3*p0 + 3*(1-t)**2*t*p1 + 3*(1-t)*t**2*p2 + t**3*p3
def polys(dr):
    subs, cur = [], []
    for it in dr['items']:
        if it[0] == 'l': seg = np.array([it[1], it[2]], float)
        elif it[0] == 'c': seg = bez(*[np.array(p, float) for p in it[1:5]])
        else: continue
        if cur and np.hypot(*(cur[-1]-seg[0])) < 0.01: cur.extend(seg[1:])
        else:
            if cur: subs.append(np.array(cur))
            cur = list(seg)
    if cur: subs.append(np.array(cur))
    return subs
STY = {((0.0,0.6,1.0),'[] 0'):'blue', ((0.0,0.6,1.0),'[ 6 4 2 4 ] 0'):'bluedh', ((0.0,0.0,0.0),'[ 6 4 2 4 ] 0'):'blackdh',
       ((0.6,1.0,0.4),'[] 0'):'green', ((0.6,1.0,0.4),'[ 6 4 ] 0'):'greenhike', ((0.45,0.39,0.34),'[] 0'):'path'}
segs = {k: [] for k in STY.values()}; hubs = []
for dr in page.get_drawings():
    col = tuple(round(x, 2) for x in dr['color']) if dr.get('color') else None
    k = STY.get((col, dr.get('dashes')))
    if k and dr['type'] == 's':
        for sp in polys(dr):
            if np.hypot(*np.diff(sp, axis=0).T).sum() > 3 and not (sp[:,0].max() < 600 and sp[:,1].max() < 340): segs[k].append(sp)   # skip legend samples
    elif dr['type'] in ('f', 'fs') and dr.get('fill') and tuple(round(x, 2) for x in dr['fill']) == (1, 1, 1):
        r = dr['rect']
        if 6 < r.width < 10 and abs(r.width-r.height) < 1.5 and r.y0 > 340: hubs.append([(r.x0+r.x1)/2, (r.y0+r.y1)/2])
labels = {}
for b_ in page.get_text('dict')['blocks']:
    for l in b_.get('lines', []):
        for sp in l['spans']:
            t = sp['text'].strip()
            if t.isdigit() and len(t) == 3: bb = sp['bbox']; labels.setdefault(t, []).append(((bb[0]+bb[2])/2, (bb[1]+bb[3])/2))
def near(sp, tid, r=16): return any(np.hypot(sp[:,0]-x, sp[:,1]-y).min() < r for x, y in labels[tid])
def chain(parts, start, stop=None):
    parts = [p.copy() for p in parts]; out = None; cur = np.array(start, float)
    while parts:
        ds = [min(np.hypot(*(p[0]-cur)), np.hypot(*(p[-1]-cur))) for p in parts]; i = int(np.argmin(ds))
        if out is not None and ds[i] > 12: break
        p = parts.pop(i)
        if np.hypot(*(p[-1]-cur)) < np.hypot(*(p[0]-cur)): p = p[::-1]
        out = p if out is None else np.vstack([out, p]); cur = out[-1]
        if stop is not None and np.hypot(*(cur-np.array(stop, float))) < 5: break
    return out, parts
def pick(style, tid): return [sp for sp in segs[style] if near(sp, tid)]
T = {}
T['100'] = [pick('path', '100')[0]]; T['101'] = [max(pick('path', '101'), key=len)]
T['102'] = pick('green', '102'); g104 = [sp for sp in segs['green'] if not near(sp, '102')]; T['104'] = sorted(g104, key=lambda p: -len(p))
T['105'] = segs['greenhike']; T['106'] = pick('blue', '106'); T['108'] = pick('blue', '108'); T['204'] = pick('blue', '204')
b200 = [sp for sp in segs['blue'] if near(sp, '200') and not near(sp, '106') and not near(sp, '108') and not near(sp, '204')]
T['200'] = [chain(b200, (593, 643))[0]]
T['202'] = [chain(segs['bluedh'], (1304, 410))[0]]
c201, rest = chain(segs['blackdh'], (1131, 657), (1329, 460)); T['201'] = [c201]; T['203'] = [chain(rest, (1329, 460))[0]]
META = {  # type and difficulty from the plan legend; phases from Matt Briney, 2026-11-19
 '100': ('path', 'Shared-use path', 'Beginner'), '101': ('path', 'Shared-use path', 'Beginner'),
 '102': ('green', 'Shared-use trail', 'Beginner'), '104': ('green', 'Shared-use trail', 'Beginner'),
 '105': ('greenhike', 'Hike-only trail', 'Beginner'), '106': ('blue', 'Shared-use trail', 'Intermediate'),
 '108': ('blue', 'Shared-use trail', 'Intermediate'), '200': ('blue', 'Shared-use trail', 'Intermediate'),
 '201': ('blackdh', 'Downhill mountain bike trail', 'Advanced'), '202': ('bluedh', 'Downhill mountain bike trail', 'Intermediate'),
 '203': ('blackdh', 'Downhill mountain bike trail', 'Advanced'), '204': ('blue', 'Shared-use trail', 'Intermediate')}
PHASE1 = {'104', '105', '106', '108'}

def resample(P, step):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; keep = np.r_[True, np.diff(d) > 1e-9]; P, d = P[keep], d[keep]
    t = np.linspace(0, d[-1], max(2, int(np.ceil(d[-1]/step))+1)); return np.c_[np.interp(t, d, P[:,0]), np.interp(t, d, P[:,1])]
HW, LIFT = 0.17, 0.035          # ribbon half-width and lift above the ground, model units
def ribbon(P, dash=None, chevrons=False):
    """P: Nx2 model XZ at fine spacing. Returns triangle soup positions (flat-ish ribbon hugging the terrain)."""
    tan = np.gradient(P, axis=0); tan /= np.maximum(np.linalg.norm(tan, axis=1, keepdims=True), 1e-9)
    nrm_ = np.c_[-tan[:,1], tan[:,0]]; Lp, Rp = P + nrm_*HW, P - nrm_*HW
    y = np.maximum.reduce([hgt(P[:,0], P[:,1]), hgt(Lp[:,0], Lp[:,1]), hgt(Rp[:,0], Rp[:,1])]) + LIFT
    y = ndi.uniform_filter1d(y, 3, mode='nearest')
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; pos = []
    for i in range(len(P)-1):
        if dash:
            ph = (0.5*(d[i]+d[i+1])) % sum(dash); on = False; acc = 0
            for j, seg in enumerate(dash):
                acc += seg
                if ph < acc: on = (j % 2 == 0); break
            if not on: continue
        A, B, C_, D_ = [Lp[i,0], y[i], Lp[i,1]], [Rp[i,0], y[i], Rp[i,1]], [Lp[i+1,0], y[i+1], Lp[i+1,1]], [Rp[i+1,0], y[i+1], Rp[i+1,1]]
        pos += [A, C_, B, B, C_, D_]
    if chevrons:                 # direction-of-travel arrowheads for the one-way downhill lines
        k = 0; nxt = 2.0
        while nxt < d[-1]-1.0:
            i = int(np.searchsorted(d, nxt)); p, t_, n_ = P[i], tan[i], nrm_[i]; yy = y[i] + 0.02
            tip, l, r = p + t_*0.55, p + n_*0.42 - t_*0.2, p - n_*0.42 - t_*0.2
            pos += [[tip[0], yy, tip[1]], [l[0], yy, l[1]], [r[0], yy, r[1]]]; nxt += 5.0
    return np.array(pos, np.float32).reshape(-1, 3), y
def flatnormals(pos):
    t = pos.reshape(-1, 3, 3); n = np.cross(t[:,1]-t[:,0], t[:,2]-t[:,0]); flip = n[:,1] < 0
    t[flip] = t[flip][:, [0,2,1]]; n[flip] *= -1; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    up = np.tile(np.array([0, 1, 0], np.float32), (len(t)*3, 1))     # straight-up normals: one even colour along the line
    return t.reshape(-1, 3), up
M_FT = 3.28084; trails = []; meshes = []
for tid in sorted(T):
    style, typ, diff = META[tid]; pieces = []; pos_all = []
    for P_pdf in T[tid]:
        X, Z = pdf2model(P_pdf[:,0], P_pdf[:,1]); P = resample(np.c_[X, Z], 0.12)
        P = np.c_[ndi.uniform_filter1d(P[:,0], 5, mode='nearest'), ndi.uniform_filter1d(P[:,1], 5, mode='nearest')]
        if style.endswith('dh') and hgt(*P[0]) < hgt(*P[-1]): P = P[::-1]        # one-way lines run downhill
        dash = {'greenhike': (0.9, 0.5), 'bluedh': (1.3, 0.5, 0.35, 0.5), 'blackdh': (1.3, 0.5, 0.35, 0.5)}.get(style)
        pos, y = ribbon(P, dash, style.endswith('dh')); pos_all.append(pos); pieces.append((P, y))
    pos, nor = flatnormals(np.vstack(pos_all))
    P, y = pieces[0]                                          # main line (the 104 lollipop loop is drawn but not played)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    len_m = sum(np.hypot(*np.diff(Pq, axis=0).T).sum() for Pq in T[tid])*200*0.3048/72        # plan length (1 in = 200 ft)
    Pg = resample(np.c_[pdf2model_terrain(T[tid][0][:,0], T[tid][0][:,1])], 0.12)     # true ground position, for the elevation figures
    elev = ndi.uniform_filter1d(hgt(Pg[:,0], Pg[:,1]), 5, mode='nearest')*VS + DZ; dz = np.diff(ndi.uniform_filter1d(elev, 9, mode='nearest'))
    if style.endswith('dh') and dz.sum() > 0: dz = -dz                                  # one-way lines are measured downhill
    k = slice(None, None, 3); pts = np.c_[P[k,0], y[k], P[k,1]]
    if not np.allclose(pts[-1, [0,2]], P[-1]): pts = np.vstack([pts, [P[-1,0], y[-1], P[-1,1]]])
    mid = int(np.searchsorted(d, d[-1]*0.5))
    trails.append({'id': tid, 'title': 'Trail '+tid, 'type': typ, 'difficulty': diff, 'style': style, 'phase': 1 if tid in PHASE1 else 2,
                   'oneWay': style.endswith('dh'), 'lengthFt': int(round(len_m*M_FT/10)*10), 'lengthMi': round(len_m/1609.344, 2),
                   'climbFt': int(round(dz[dz>0].sum()*M_FT/5)*5), 'descentFt': int(round(-dz[dz<0].sum()*M_FT/5)*5),
                   'lowFt': int(round(elev.min()*M_FT)), 'highFt': int(round(elev.max()*M_FT)),
                   'position': f'{P[mid,0]:.2f} {y[mid]+0.25:.2f} {P[mid,1]:.2f}', 'path': np.round(pts, 2).tolist()})
    meshes.append({'name': 'TRAIL_'+tid, 'material': f"trail {style} p{1 if tid in PHASE1 else 2}", 'pos': pos, 'nor': nor})
    print(tid, typ, diff, 'phase', trails[-1]['phase'], trails[-1]['lengthFt'], 'ft', trails[-1]['lengthMi'], 'mi  +', trails[-1]['climbFt'], '-', trails[-1]['descentFt'], 'tris', len(pos)//3)
# hubs/junctions: small white discs with a dark rim
hx, hz = pdf2model(*np.array(hubs).T); hub_pos = []; rim_pos = []
for X, Z in zip(hx, hz):
    yy = max(hgt(X, Z), *(hgt(X+0.3*np.cos(a_), Z+0.3*np.sin(a_)) for a_ in np.linspace(0, 6.28, 8, endpoint=False))) + LIFT + 0.03
    for r_, yo, dst in ((0.42, 0.0, rim_pos), (0.30, 0.012, hub_pos)):
        ang = np.linspace(0, 2*np.pi, 21)
        for i in range(20): dst += [[X, yy+yo, Z], [X+r_*np.cos(ang[i+1]), yy+yo, Z+r_*np.sin(ang[i+1])], [X+r_*np.cos(ang[i]), yy+yo, Z+r_*np.sin(ang[i])]]
for nm, mat_, pp in (('TRAIL_HUBS_rim', 'trail hub rim', rim_pos), ('TRAIL_HUBS', 'trail hub', hub_pos)):
    pos, nor = flatnormals(np.array(pp, np.float32)); meshes.append({'name': nm, 'material': mat_, 'pos': pos, 'nor': nor})
print('hubs', len(hubs))

# ---------- write ----------
blob = bytearray(); idxj = {'ext': {}, 'meshes': []}
def put(a): o = len(blob); blob.extend(np.ascontiguousarray(a).tobytes()); return [o, int(a.size)]
idxj['ext'] = {'pos': put(ext_pos), 'nor': put(ext_nor), 'idx': put(ext_idx)}
for m in meshes: idxj['meshes'].append({'name': m['name'], 'material': m['material'], 'pos': put(m['pos']), 'nor': put(m['nor'])})
open(OUT+'/geom.bin', 'wb').write(blob); json.dump(idxj, open(OUT+'/geom.json', 'w'))
json.dump({'network': 'Chord Energy Badlands Gateway Trails Network', 'source': 'Trail Concept Plan, Trail Solutions (IMBA), February 2026. Planning-level alignments.',
           'hubs': [f'{X:.2f} {hgt(X,Z)+0.1:.2f} {Z:.2f}' for X, Z in zip(hx, hz)], 'trails': trails}, open(OUT+'/trails.json', 'w'), separators=(',', ':'))
# heightfield for marker occlusion and the trail preview camera: old values (with buildings) where they exist, terrain elsewhere
old = json.load(open(OLD_HF)); oh = np.array(old['h'], float).reshape(old['nz'], old['nx'])
st = 0.6; hx0, hz0 = -97.0, -150.4; hnx, hnz = int((102.2-hx0)/st)+1, int((-23.0-hz0)/st)+1
QX, QZ = np.meshgrid(hx0 + st*np.arange(hnx), hz0 + st*np.arange(hnz))
ins = (QX >= X0)&(QX <= X1)&(QZ >= Z0)&(QZ <= Z1)
ter = np.where(ins, hgt(QX, QZ), -9999.0)
oi = np.round((QX-old['x0'])/old['step']).astype(int); oj = np.round((QZ-old['z0'])/old['step']).astype(int)
ov = (oi>=0)&(oi<old['nx'])&(oj>=0)&(oj<old['nz']); oldv = np.where(ov, oh[np.clip(oj,0,old['nz']-1), np.clip(oi,0,old['nx']-1)], -9999.0)
hf = np.where(oldv > -9000, np.maximum(oldv, np.where(ter > -9000, ter, oldv)), ter)
print('old hf min/max', oh.min(), oh.max(), 'invalid share', (oh < -9000).mean())
json.dump({'x0': hx0, 'z0': hz0, 'step': st, 'nx': hnx, 'nz': hnz, 'h': [round(float(x), 2) if x > -9000 else -9999 for x in hf.ravel()]}, open(OUT+'/heightfield.json', 'w'), separators=(',', ':'))
np.save(OUT+'/Yu.npy', Yu.astype(np.float32)); np.save(OUT+'/mask.npy', mask)
