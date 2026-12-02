# Directions

`build_directions.py` writes `../../directions.json`, the walking routes the campus map draws from the parking lot (or the drop-off loop) to each interior stop.

```bash
cd tools/directions
python3 build_directions.py     # needs numpy and shapely
```

It reads `interior.json`, `heightfield.json`, `tools/interior/web2ft.json` and `tools/interior/route_cm.json`, all in this repo.

- `SEGS` holds the path segments. Outdoor points are `('m', x, z)` in model units (use `?edit` on the map and right-click to read a position). Indoor points are `('w', u, v)` in pixels of the published exhibit map at 1767 px wide.
- `frm` names the segment walked before this one. A dict picks by option: `start` (`lot` or `drop`) or `level` (`stairs` or `elevator`).
- `step` is the written instruction that starts at that segment. `DEST` gives each stop its last segment and its closing line.
- Gallery routes are cut from the recommended exhibit route in `tools/interior/route_cm.json`.
- `DOORS` lists the doorways drawn on the map. An entry with `vestibule` (depth in feet) gets a glass box and a second pair of doors on its outer face.

## Where the indoor waypoints come from

Indoor waypoints (`'i'` points) are typed in model units, read off sheets A201 (main floor) and A202 (upper floor) after fitting them to the model's shell. The gallery route still comes from the published exhibit map and is moved onto the same frame by `FIX`. The drawings themselves are not in this repo. Only public rooms and doors are used; back-of-house rooms are never named or drawn.
