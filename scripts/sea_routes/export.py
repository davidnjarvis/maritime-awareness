"""Step 1 of the predicted-route check: write the viewer's own land and lakes (data/geo) and all fixes and routes as flat
binary files for landroute.exe.   usage: python export.py <repo> <work folder>"""
import gzip, json, os, sys, numpy as np
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from viewer_data import load
repo, out = sys.argv[1:3]; g = repo + "/data/geo"

def varints(path):
    u = np.frombuffer(gzip.open(path).read(), np.uint8).astype(np.int64); end = np.flatnonzero(u < 128); st = np.r_[0, end[:-1] + 1]
    v = np.zeros(len(end), np.int64); n = end - st + 1
    for k in range(n.max()): m = n > k; v[m] |= (u[st[m] + k] & 127) << (7 * k)
    return v

def read(path, q):
    v = varints(path); z = np.where(v & 1, -((v + 1) >> 1), v >> 1); o = 1; items = []
    for _ in range(v[0]):
        a, b, nr = v[o:o + 3]; o += 3; rs = []
        for _ in range(nr): m = v[o]; rs.append(np.cumsum(z[o + 1:o + 1 + 2 * m].reshape(-1, 2), 0) / q); o += 1 + 2 * m
        items.append((int(a), int(b), rs))
    return items

def job(a): return read(*a)

def write(name, rings):   # n rings; then for each: n points, points; the edge flag is worked out from the cell size (0 = no cuts)
    with open(f"{out}/{name}", "wb") as f:
        np.array([len(rings)], np.uint32).tofile(f)
        for sub, r in rings: np.array([len(r), sub], np.uint32).tofile(f); r.astype(np.float64).tofile(f)
    print(name, len(rings), "rings", sum(len(r) for _, r in rings), "points")

if __name__ == "__main__":
    ix = json.load(open(g + "/index.json")); L2 = set(ix["L2"]); L3 = set(ix["L3"]); rings = []
    with ProcessPoolExecutor(12) as ex:
        n2, n3 = sorted(L2), sorted(L3)
        r2 = ex.map(job, [(f"{g}/L2_{n}.bin.gz", 20000) for n in n2], chunksize=8); r3 = ex.map(job, [(f"{g}/L3_{n}.bin.gz", 100000) for n in n3], chunksize=16)
        for a, b, rs in read(g + "/land1.bin.gz", 1000):      # the same choice as lib/geomap.js at full zoom
            if f"{a}_{b}" not in L2: rings += [(20, r) for r in rs]
        for it in r2:
            for a, b, rs in it:
                if f"{a}_{b}" not in L3: rings += [(5, r) for r in rs]
        for it in r3:
            for a, b, rs in it: rings += [(1, r) for r in rs]
    write("land.bin", rings); write("lakes.bin", [(0, r) for _, _, rs in read(g + "/lakes.bin.gz", 10000) for r in rs])
    D = load(repo); N = len(D.t); D.t.astype(np.uint32).tofile(out + "/t.bin"); D.lat.astype(np.int32).tofile(out + "/lat.bin"); D.lon.astype(np.int32).tofile(out + "/lon.bin")
    D.start.astype(np.uint32).tofile(out + "/start.bin"); json.dump([s[0] for s in D.ships], open(out + "/mmsi.json", "w"))
    # routes.bin: counts of routes, waypoints and gaps; hop numbers; offsets (one more than routes); latitudes; longitudes (1/100000 degree); gap hops
    seg = np.array(sorted(D.routes)); w = [D.routes[j] for j in seg.tolist()]; off = np.r_[0, np.cumsum([len(r) for r in w])]; w = np.concatenate(w); gap = np.flatnonzero(D.kind == 2)
    with open(out + "/routes.bin", "wb") as f:
        for v, t in (([len(seg), len(w), len(gap)], "<u4"), (seg, "<u4"), (off, "<u4"), (w[:, 0], "<i4"), (w[:, 1], "<i4"), (gap, "<u4")): np.asarray(v).astype(t).tofile(f)
    print("fixes", N, "tracks", len(D.ships))
