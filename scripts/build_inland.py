"""Cut the inland water that ships use (fetch_waterways.py) out of the land files made by build_geo.py.
usage: python build_inland.py <work folder with water.pkl and the exported fixes> <geo folder from build_geo.py> <OUT geo folder>"""
import sys, os, json, math, pickle, collections, shutil, time
import numpy as np, shapely
from concurrent.futures import ProcessPoolExecutor
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "sea_routes")]
from build_geo import LEVELS, dense, enc, pack, polys
# per level: widen (degrees, so that narrow water stays open and joins the simplified coast), simplify, smallest water area (deg2)
WL = {3: (.0003, .0002, 0), 2: (.0008, .0009, .000004), 1: (.004, .004, .0008)}

# lock lanes of the Panama Canal (Gatun, Agua Clara, Pedro Miguel, Miraflores, Cocoli): the gates break the water in the source data
LOCKS = [[(-79.9222, 9.2810), (-79.9245, 9.2620)], [(-79.9132, 9.2810), (-79.9108, 9.2610)], [(-79.6185, 9.0225), (-79.6085, 9.0115)], [(-79.5970, 9.0020), (-79.5850, 8.9840)], [(-79.5955, 8.9885), (-79.5850, 8.9755)]]

def read(path, q):
    import gzip
    u = np.frombuffer(gzip.open(path).read(), np.uint8).astype(np.int64); end = np.flatnonzero(u < 128); st = np.r_[0, end[:-1] + 1]; v = np.zeros(len(end), np.int64); n = end - st + 1
    for k in range(n.max()): m = n > k; v[m] |= (u[st[m] + k] & 127) << (7 * k)
    z = np.where(v & 1, -((v + 1) >> 1), v >> 1); o = 1; it = {}
    for _ in range(v[0]):
        a, b, nr = v[o:o + 3]; o += 3; rs = []
        for _ in range(nr): m = v[o]; rs.append(np.cumsum(z[o + 1:o + 1 + 2 * m].reshape(-1, 2), 0) / q); o += 1 + 2 * m
        it[int(a), int(b)] = rs
    return it

def area(r): x, y = r.T; return .5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))

def merge(a):   # water of one 1-degree cell, from the tiles around it
    k, ps = a; box = shapely.box(k[0] - 180, k[1] - 90, k[0] - 179, k[1] - 89); u = shapely.union_all(shapely.buffer(ps, .0003, quad_segs=2)); u = shapely.make_valid(shapely.simplify(u, .0002))
    return k, [p for p in polys(shapely.intersection(u, box)) if p.area > 1e-7]

def cutcell(a):   # land rings of a cell minus water
    l, k, rs, water = a; L = LEVELS[l]; s = L["sub"]; box = (k[0] * s - 180, k[1] * s - 90, (k[0] + 1) * s - 180, min(90, (k[1] + 1) * s - 90))
    ext = [r for r in rs if area(r) > 0]; hol = [r for r in rs if area(r) <= 0]
    g = shapely.make_valid(shapely.union_all([shapely.make_valid(shapely.Polygon(r)) for r in ext]))
    if hol: g = shapely.difference(g, shapely.union_all([shapely.make_valid(shapely.Polygon(r)) for r in hol]))
    w, tol, amin = WL[l]
    if l < 3: water = [p for p in water if p.area > amin]; water = [shapely.make_valid(shapely.simplify(shapely.union_all(shapely.buffer(water, w, quad_segs=2)), tol))] if water else []
    if water: g = shapely.difference(g, shapely.union_all(water))
    c = math.cos(math.radians(min(85, abs(box[1] + s / 2)))); out = []
    for p in polys(shapely.make_valid(shapely.intersection(g, shapely.box(*box)))):
        if p.area * 111.2 ** 2 * c < L["area"]: continue
        p = shapely.geometry.polygon.orient(shapely.normalize(p))
        for i, r in enumerate([p.exterior, *p.interiors]):
            r = np.asarray(r.coords)
            if i and abs(area(r)) * 111.2 ** 2 * c < L["area"] / 2: continue
            e = enc(dense(r, s, L["dens"]), L["q"])
            if e: out.append(e)
    return l, k, out

if __name__ == "__main__":
    w, src, out = sys.argv[1:4]; t0 = time.time(); os.makedirs(out, exist_ok=True); P = pickle.load(open(w + "/water.pkl", "rb")); N = 1024
    P["locks", 0] = [shapely.buffer(shapely.LineString(l), .0006) for l in LOCKS]
    cells = collections.defaultdict(list)
    for (x, y), ps in P.items():
        for p in ps:
            b = p.bounds
            for i in range(math.floor(b[0] + 179.999), math.floor(b[2] + 180.001) + 1):
                for j in range(math.floor(b[1] + 89.999), math.floor(b[3] + 90.001) + 1): cells[i, j].append(p)
    with ProcessPoolExecutor(14) as ex:
        W = dict(ex.map(merge, sorted(cells.items(), key=lambda c: -len(c[1])), chunksize=2)); W = {k: v for k, v in W.items() if v}
        flat = [(k, p) for k, v in W.items() for p in v]; geo = [p for _, p in flat]; tree = shapely.STRtree(geo); par = list(range(len(flat))); print("water pieces", len(flat), f"{time.time() - t0:.0f} s", flush=True)
        def find(i):
            while par[i] != i: par[i] = par[par[i]]; i = par[i]
            return i
        near = tree.query(geo, predicate="dwithin", distance=.0002)
        for a, b in near.T.tolist():
            if a != b and flat[a][0] != flat[b][0]: par[find(a)] = find(b)
        k = np.fromfile(w + "/old_kind.bin", np.uint8); r = np.fromfile(w + "/old_runs.bin", np.float32).reshape(-1, 6); la = np.fromfile(w + "/lat.bin", np.int32) * 1e-5; lo = np.fromfile(w + "/lon.bin", np.int32) * 1e-5
        on = (r[:, 2] > 0) | np.r_[False, (r[:-1, 3] > 0) & (k[:-1] > 0)]; pts = shapely.points(lo[on], la[on]); hit = tree.query(pts, predicate="dwithin", distance=.002); cnt = collections.Counter(find(i) for i in hit[1].tolist())
        print("fixes on land", on.sum(), "in or by this water", len(set(hit[0].tolist())), "bodies used", len(cnt))
        keep = collections.defaultdict(list); used = {c for c, n in cnt.items() if n >= 3}
        for i, (c, p) in enumerate(flat):
            if find(i) in used: keep[c].append(p)
        print("pieces kept", sum(map(len, keep.values())), "points", sum(shapely.get_num_coordinates(p) for v in keep.values() for p in v), "cells", len(keep), flush=True)
        ix = json.load(open(src + "/index.json")); L1 = read(src + "/land1.bin.gz", 1000)
        fine = {l: {} for l in (2, 3)}
        for l in (2, 3):
            m = LEVELS[l]["file"] // LEVELS[l]["sub"]; have = set(ix[f"L{l}"]); s = LEVELS[l]["sub"]
            for f in {(i // LEVELS[l]["file"], j // LEVELS[l]["file"]) for i, j in keep}:
                n = f"{f[0]}_{f[1]}"
                if n in have: fine[l][f] = read(f"{src}/L{l}_{n}.bin.gz", LEVELS[l]["q"])
                else:       # was all land (or no land worth a file): start from full squares where the coarser level has land
                    it = {}
                    for i in range(f[0] * m, f[0] * m + m):
                        for j in range(f[1] * m, min(180 // s, f[1] * m + m)):
                            x, y = i * s - 180, j * s - 90; it[i, j] = [np.array([(x, y), (x + s, y), (x + s, y + s), (x, y + s)], float)]
                    if l == 2 and f not in L1: continue
                    if l == 3:
                        up = fine[2].get((f[0] // 4, f[1] // 4)); n2 = f"{f[0] // 4}_{f[1] // 4}"; c5 = up.get(f) if up is not None else None
                        if c5 is None or len(c5) != 1 or area(c5[0]) < 24.99: print("  L3", n, "not all land below, left as is"); continue
                    fine[l][f] = it
        jobs = []
        for l in (2, 3):
            s = LEVELS[l]["sub"]
            for f, it in fine[l].items():
                for c, rs in it.items():
                    ws = keep.get(c, []) if l == 3 else [p for i in range(c[0] * 5, c[0] * 5 + 5) for j in range(c[1] * 5, c[1] * 5 + 5) for p in keep.get((i, j), [])]
                    if ws: jobs.append((l, c, rs, ws))
        by20 = collections.defaultdict(list)
        for (i, j), ps in keep.items(): by20[i // 20, j // 20] += ps
        jobs += [(1, c, L1[c], ws) for c, ws in by20.items() if c in L1]; jobs.sort(key=lambda a: -sum(shapely.get_num_coordinates(p) for p in a[3]) - sum(map(len, a[2])))
        done = {1: {}, 2: {}, 3: {}}
        for l, c, rs in ex.map(cutcell, jobs): done[l][c] = rs
    print("cells cut", {l: len(v) for l, v in done.items()}, f"{time.time() - t0:.0f} s", flush=True)
    for f in os.listdir(src): shutil.copy(f"{src}/{f}", f"{out}/{f}")
    def e0(rs, q): return [x for x in (enc(np.vstack([r, r[:1]]), q) for r in rs) if x]
    write = lambda p, it, l: open(p, "wb").write(pack([(c[0], c[1], rs) for c, rs in sorted(((c, done[l][c] if c in done[l] else e0(r, LEVELS[l]["q"])) for c, r in it.items())) if rs]))
    write(out + "/land1.bin.gz", L1, 1)
    for l in (2, 3):
        for f, it in fine[l].items():
            if any(c in done[l] for c in it): write(f"{out}/L{l}_{f[0]}_{f[1]}.bin.gz", it, l); n = f"{f[0]}_{f[1]}"; n in ix[f"L{l}"] or ix[f"L{l}"].append(n)
    # the coarse Natural Earth outline of a lake goes where the finer water now shows it (mostly) whole
    import gzip
    kp = [p for v in keep.values() for p in v]; kt = shapely.STRtree(kp); lk = []; gone = 0; u = gzip.open(src + "/lakes.bin.gz").read(); o = 0
    def vi():
        global o; s_ = v_ = 0
        while 1:
            b_ = u[o]; o += 1; v_ |= (b_ & 127) << s_; s_ += 7
            if b_ < 128: return v_
    for _ in range(vi()):
        a, b, nr = vi(), vi(), vi(); raw = []; ring = []
        for _ in range(nr):
            o0 = o; m = vi(); x = y = 0; pt = []
            for _ in range(m): d = vi(); x += -(d + 1) // 2 if d & 1 else d // 2; d = vi(); y += -(d + 1) // 2 if d & 1 else d // 2; pt.append((x / 1e4, y / 1e4))
            raw.append(u[o0:o]); ring.append(pt)
        g = shapely.make_valid(shapely.Polygon(ring[0], ring[1:])); h = kt.query(g); cov = sum(shapely.area(shapely.intersection(np.array([kp[i] for i in h]), g))) / g.area if len(h) else 0
        if cov > .8: gone += 1
        else: lk.append((a, b, raw))
    open(out + "/lakes.bin.gz", "wb").write(pack(lk)); print("lakes replaced", gone, "kept", len(lk))
    json.dump(ix, open(out + "/index.json", "w"), separators=(",", ":")); print("files", len(os.listdir(out)), "MB", round(sum(os.path.getsize(f"{out}/{f}") for f in os.listdir(out)) / 1e6, 1), f"{time.time() - t0:.0f} s")
