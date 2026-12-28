"""Inland water that ships sail on (tidal rivers, harbours, lagoons, canals), which the OpenStreetMap coastline leaves out.
Reads the water polygons of OpenStreetMap vector tiles (OpenFreeMap, zoom 10), starting at tiles that hold ship fixes on "land"
and following the water from tile to tile, only inside the area the ships' hops cover.
usage: python fetch_waterways.py <work folder with tiles10.json, old_*.bin> <cache folder>   -> <work>/water.pkl"""
import sys, os, json, math, pickle, time, urllib.request, gzip
import numpy as np, shapely
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
Z = 10; N = 2 ** Z

def get(a):
    url, cache, x, y = a; p = f"{cache}/{x}_{y}.pbf"
    if os.path.exists(p): return x, y
    for k in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url.format(z=Z, x=x, y=y), headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}), timeout=40); d = r.read()
            if d[:2] == b"\x1f\x8b": d = gzip.decompress(d)
            open(p + ".t", "wb").write(d); os.replace(p + ".t", p); return x, y
        except urllib.error.HTTPError as e:
            if e.code in (404, 204): open(p, "wb").close(); return x, y
            time.sleep(1.5 * 2 ** k)
        except Exception: time.sleep(1.5 * 2 ** k)
    return None

def dec(a):
    """-> tile, polygons in lon/lat (inland water only), sides of the tile the water runs out of"""
    import mapbox_vector_tile as mvt
    cache, x, y = a; d = open(f"{cache}/{x}_{y}.pbf", "rb").read(); out = []; go = set()
    if not d: return x, y, out, go
    t = mvt.decode(d, default_options={"y_coord_down": True}).get("water")
    if not t: return x, y, out, go
    E = t["extent"]; box = shapely.box(0, 0, E, E)
    for f in t["features"]:
        q = f["properties"]
        if q.get("class") in ("ocean", "swimming_pool", "pond") or q.get("intermittent"): continue
        g = shapely.geometry.shape(f["geometry"])
        if not g.is_valid: g = shapely.make_valid(g)
        for p in shapely.get_parts(shapely.intersection(g, box)):
            if p.geom_type != "Polygon" or p.area < 90: continue        # about 0.01 square km
            b = p.bounds
            if b[0] < 2: go.add((-1, 0))
            if b[1] < 2: go.add((0, -1))
            if b[2] > E - 2: go.add((1, 0))
            if b[3] > E - 2: go.add((0, 1))
            out.append(shapely.transform(p, lambda v: np.c_[(x + v[:, 0] / E) / N * 360 - 180, np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + v[:, 1] / E) / N))))]))
    return x, y, out, go

if __name__ == "__main__":
    w, cache = sys.argv[1:3]; ok = {tuple(t) for t in json.load(open(w + "/tiles10.json"))}; url = json.load(urllib.request.urlopen(urllib.request.Request("https://tiles.openfreemap.org/planet", headers={"User-Agent": "Mozilla/5.0"})))["tiles"][0]
    k = np.fromfile(w + "/old_kind.bin", np.uint8); r = np.fromfile(w + "/old_runs.bin", np.float32).reshape(-1, 6); la = np.fromfile(w + "/lat.bin", np.int32) * 1e-5; lo = np.fromfile(w + "/lon.bin", np.int32) * 1e-5
    on = (r[:, 2] > 0) | np.r_[False, (r[:-1, 3] > 0) & (k[:-1] > 0)]
    todo = set(zip(np.floor((lo[on] + 180) / 360 * N).astype(int).tolist(), np.floor((1 - np.arcsinh(np.tan(np.radians(la[on]))) / np.pi) / 2 * N).astype(int).tolist())); done = set(); P = {}; t0 = time.time(); bad = 0
    with ThreadPoolExecutor(12) as tp, ProcessPoolExecutor(12) as pp:
        while todo:
            got = [g for g in tp.map(get, [(url, cache, *t) for t in sorted(todo)])]; bad += got.count(None); done |= todo; new = set()
            for x, y, ps, go in pp.map(dec, [(cache, *g) for g in got if g], chunksize=16):
                if ps: P[x, y] = ps
                new |= {(x + i, y + j) for i, j in go}
            todo = {t for t in new if t in ok and t not in done}; print(len(done), "tiles, next", len(todo), f"{time.time() - t0:.0f} s, failed {bad}", flush=True)
    pickle.dump(P, open(w + "/water.pkl", "wb")); print("tiles with inland water", len(P), "polygons", sum(map(len, P.values())), "points", sum(shapely.get_num_coordinates(p) for v in P.values() for p in v))
