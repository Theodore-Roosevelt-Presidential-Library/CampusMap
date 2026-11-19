# tools/trails

Reference scripts for the Trails view. They need the trail plan PDF and a lidar tile, which are not in this repo.

Order:
1. `dump_meshes.mjs TRPL_campus_web.glb` → `dump.json`, `dump.bin` (world-space meshes; `L A N D` is saved from it as `land_v.npy`).
2. Lidar: USGS 3DEP elevation, exported as a 1 m GeoTIFF in EPSG:26913 for the box in `georef.json` (`dem`), saved as `dem1m.tif` with `dem1m.txt` holding the box.
3. `georef.json` — model ↔ UTM fit of the model terrain to the lidar (scale `s` m per model unit, rotation `th`, offsets, vertical scale `vs`, datum offset `dz`).
4. `pdf2utm.json` — plan PDF points ↔ UTM (2×3 affine), from matching the plan's hillshade base to the lidar.
5. `fit_campus.py` → `campus_fit.json` (plan site line work ↔ the model's built campus) and `overlay2.png` to check by eye.
6. `build_geometry.py plan.pdf old_heightfield.json outdir` → `geom.json`, `geom.bin`, `trails.json`, `heightfield.json`.
7. `build_walks.py dump.json dump.bin campus_fit.json trails.json` adds the campus walks to `trails.json`.
8. `add_to_glb.mjs in.glb geom.json geom.bin out.glb` (needs `@gltf-transform/core`, `extensions`, `functions` and `draco3dgltf`). Re-running replaces the earlier trail and terrain-extension nodes.

Phases are set in `build_geometry.py` (`PHASE1`).
