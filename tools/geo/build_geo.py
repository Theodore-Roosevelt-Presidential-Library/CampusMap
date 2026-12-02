#!/usr/bin/env python3
"""Build geo.json: how the viewer turns a phone's GPS position into a place on the model.

Run from this folder:  python3 build_geo.py
Reads  ../trails/georef.json (model terrain fitted to USGS lidar, UTM zone 13N), ../trails/pdf2utm.json and
       ../trails/campus_fit.json (the built campus fitted to the trail plan's site line work)
Writes ../../geo.json

The model is not one uniform scale: the terrain is 9.45 m per unit, the built campus 9.95 m, and the Library building itself
10.58 m (sheet A201 fitted to its walls). So a position is first placed with the campus fit, and inside a circle around the
building it is pulled toward the building's centre by the ratio of the two scales. Good to a few metres at best; phone GPS is
worse than that indoors. Check on site at known spots before relying on it.
"""
import json, os
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); T = os.path.join(H, '..', 'trails')
g = json.load(open(os.path.join(T, 'georef.json'))); G = np.array(json.load(open(os.path.join(T, 'pdf2utm.json'))))
f = json.load(open(os.path.join(T, 'campus_fit.json'))); c0 = np.array(f['c0']); k, a, tx, ty = f['q']
c, s = np.cos(g['th']), np.sin(g['th'])
def model2utm(X, Z):
    E = g['tE'] + g['s'] * (c * X - s * Z); N = g['tN'] + g['s'] * (-s * X - c * Z)                 # terrain fit
    P = np.c_[(E - G[0, 2]) / G[0, 0], 1728 - (N - G[1, 2]) / G[1, 1]]                              # onto the plan sheet
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]); P = c0 + k * (P - c0) @ R.T + [tx, ty]   # campus fit
    return np.c_[G[0, 0] * P[:, 0] + G[0, 2], G[1, 1] * (1728 - P[:, 1]) + G[1, 2]]
X, Z = np.meshgrid(np.linspace(-34, -16, 12), np.linspace(-86, -50, 16)); X, Z = X.ravel(), Z.ravel()
U = model2utm(X, Z)
A = np.c_[U, np.ones(len(U))]; mx = np.linalg.lstsq(A, X, rcond=None)[0]; mz = np.linalg.lstsq(A, Z, rcond=None)[0]
err = np.hypot(A @ mx - X, A @ mz - Z).max()
m_per_unit = 1 / np.hypot(mx[0], mz[0])
BUILDING_M_PER_UNIT = 34.727 * 0.3048
WEST = [(-30.50, -76.42), (-30.03, -75.80), (-29.78, -75.45), (-29.55, -75.27), (-29.20, -75.17), (-28.75, -75.30), (-27.87, -75.93), (-26.46, -76.89),
        (-25.15, -78.50), (-24.30, -79.60), (-24.13, -80.00), (-24.58, -80.85), (-24.99, -81.55), (-26.27, -82.41), (-28.22, -83.96), (-30.83, -78.50)]
EAST = [(-26.46, -74.90), (-24.61, -77.26), (-23.65, -78.08), (-23.03, -77.80), (-21.84, -76.26), (-22.73, -74.28), (-24.45, -73.95), (-26.24, -73.51),
        (-26.72, -74.25), (-26.61, -74.71)]
out = {'_comment': 'GPS to model. Built by tools/geo/build_geo.py.', 'zone': 13,
       'utm2model': [[float(v) for v in mx], [float(v) for v in mz]],
       'building': {'c': [-26.3, -77.6], 'r': 6.5, 'k': round(float(m_per_unit / BUILDING_M_PER_UNIT), 4)},
       'foot': [WEST, EAST], 'floor': 1.179}
json.dump(out, open(os.path.join(H, '..', '..', 'geo.json'), 'w'), separators=(',', ':'))
ctr = model2utm(np.array([-26.3]), np.array([-77.6]))[0]
print('campus m/unit', round(float(m_per_unit), 3), 'fit err units', round(float(err), 5), 'building k', out['building']['k'], 'building centre UTM', ctr.round(1))
