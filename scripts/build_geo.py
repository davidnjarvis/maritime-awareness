"""Build the globe viewer's detailed geography (data/geo/).
usage: python build_geo.py <land_polygons.shp> <folder with Natural Earth 10m shapefiles> <OUT folder>

Land: OpenStreetMap land polygons (osmdata.openstreetmap.de, land-polygons-complete-4326; (c) OpenStreetMap contributors,
ODbL), simplified to three levels and cut into cells:
  L1  land1.bin.gz        about 800 m, whole world, 20 degree cells
  L2  L2_<x>_<y>.bin.gz   about 150 m, one file per 20 degree cell, holding 5 degree cells
  L3  L3_<x>_<y>.bin.gz   about 40 m, one file per 5 degree cell, holding 1 degree cells
A level's file is written only where there is coast; elsewhere the viewer keeps the coarser cell (all land or all sea).
Natural Earth 1:10m (public domain): borders, states/provinces, lakes, cities.

Binary format (gzip): unsigned varints; signed values zigzag. n_items, then per item: meta1, meta2, n_rings, then per
ring n_points and the points (first absolute, then differences), as integers of 1/Q degree.
"""
import sys, os, gzip, json, struct, math, time, collections
import numpy as np, shapely
from concurrent.futures import ProcessPoolExecutor
LEVELS = {1: dict(tol=.0072, area=.5, sub=20, file=360, q=1000, dens=1.0),
          2: dict(tol=.00135, area=.02, sub=5, file=20, q=20000, dens=.25),
          3: dict(tol=.00036, area=.003, sub=1, file=5, q=100000, dens=.05)}


def shp_index(p):
    b = np.memmap(p, dtype=np.uint8, mode="r"); o = 100; out = []
    while o < len(b):
        n = struct.unpack(">i", b[o + 4:o + 8].tobytes())[0] * 2
        if n > 4: out.append((o + 8, n))
        o += 8 + n
    return out


def read_poly(b, o):
    nr, npt = struct.unpack("<ii", b[o + 36:o + 44].tobytes())
    parts = np.frombuffer(b[o + 44:o + 44 + 4 * nr].tobytes(), "<i4"); a = o + 44 + 4 * nr
    xy = np.frombuffer(b[a:a + 16 * npt].tobytes(), "<f8").reshape(-1, 2)
    rings = [r for r in np.split(xy, parts[1:]) if len(r) > 3]
    return shapely.polygons(shapely.linearrings(rings[0]), [shapely.linearrings(r) for r in rings[1:]] or None)


def polys(g):
    return [x for x in shapely.get_parts(shapely.get_parts(g)) if x.geom_type == "Polygon" and not x.is_empty]


def clip(g, box):
    try:
        c = shapely.clip_by_rect(g, *box)
        if not shapely.is_valid(c): c = shapely.make_valid(c)
    except shapely.GEOSException:
        c = shapely.intersection(shapely.make_valid(g), shapely.box(*box))
    return polys(c)


def cut(ps, sizes, out):
    """cut polygons into cells of sizes[-1] degrees, going through the coarser sizes first"""
    s = sizes[0]
    for p in ps:
        x0, y0, x1, y1 = p.bounds
        ix0, iy0, ix1, iy1 = (int(math.floor(v)) for v in ((x0 + 180) / s, (y0 + 90) / s, (x1 + 180) / s, (y1 + 90) / s))
        for ix in range(max(ix0, 0), min(ix1, 360 // s - 1) + 1):
            for iy in range(max(iy0, 0), min(iy1, math.ceil(180 / s) - 1) + 1):
                box = (ix * s - 180, iy * s - 90, (ix + 1) * s - 180, min(90, (iy + 1) * s - 90))
                c = [p] if (x0 >= box[0] and x1 <= box[2] and y0 >= box[1] and y1 <= box[3]) else clip(p, box)
                if not c: continue
                if len(sizes) > 1: cut(c, sizes[1:], out)
                else: out[(ix, iy)].extend(c)


def dense(r, s, step):
    """extra points along cell edges, at fixed places, so neighbouring cells meet exactly on the curved globe"""
    out = []; e = 1e-9
    for a, b in zip(r[:-1], r[1:]):
        out.append(a)
        for k in (0, 1):
            off = (a[1 - k] + (90 if k == 0 else 180)) / s
            if abs(a[1 - k] - b[1 - k]) < e and abs(off - round(off)) < 1e-7:
                lo, hi = sorted((a[k], b[k])); t = np.arange(math.floor(lo / step) + 1, math.ceil(hi / step)) * step
                t = t[(t > lo + e) & (t < hi - e)]
                if b[k] < a[k]: t = t[::-1]
                for v in t: out.append((v, a[1]) if k == 0 else (a[0], v))
                break
    out.append(r[-1]); return np.array(out)


def vi(n, o):
    while n > 127: o.append(n & 127 | 128); n >>= 7
    o.append(n)
def zz(n): return n * 2 if n >= 0 else -n * 2 - 1


def enc(r, q, closed=True):
    p = np.rint(np.asarray(r) * q).astype(np.int64)
    keep = np.r_[True, np.any(p[1:] != p[:-1], 1)]; p = p[keep]
    if closed:
        if len(p) > 1 and (p[0] == p[-1]).all(): p = p[:-1]
        if len(p) < 3: return None
    elif len(p) < 2: return None
    o = bytearray(); vi(len(p), o); d = np.vstack([p[:1], np.diff(p, axis=0)])
    for x, y in d.tolist(): vi(zz(x), o); vi(zz(y), o)
    return bytes(o)


def full(ix, iy, L):
    """the encoding of a cell that is all land"""
    s = L["sub"]; p = shapely.geometry.polygon.orient(shapely.normalize(shapely.box(ix * s - 180, iy * s - 90, (ix + 1) * s - 180, min(90, (iy + 1) * s - 90))))
    return enc(dense(np.asarray(p.exterior.coords), s, L["dens"]), L["q"])


def work(a):
    path, jobs = a; b = np.memmap(path, dtype=np.uint8, mode="r"); res = {l: collections.defaultdict(list) for l in LEVELS}; npt = collections.Counter()
    for o in jobs:
        g = read_poly(b, o); x0, y0, x1, y1 = g.bounds; c = math.cos(math.radians(min(85, abs(y0 + y1) / 2))); small = y1 - y0 < 5
        km2 = shapely.area(g) * 111.2 ** 2 * c
        src = shapely.transform(g, lambda v: v * [c, 1]) if small else g
        for l in (3, 2, 1):
            L = LEVELS[l]
            if km2 < L["area"]: break
            n = shapely.get_num_coordinates(src); s = shapely.simplify(src, L["tol"], preserve_topology=n < 20000)
            if not shapely.is_valid(s): s = shapely.make_valid(s)
            src = s; g2 = shapely.transform(s, lambda v: v / [c, 1]) if small else s; cells = collections.defaultdict(list)
            cut(polys(g2), {1: [20], 2: [20, 5], 3: [20, 5, 1]}[l], cells)
            for k, ps in cells.items():
                for p in ps:
                    p = shapely.normalize(p); p = shapely.geometry.polygon.orient(p)
                    for i, r in enumerate([p.exterior, *p.interiors]):
                        r = np.asarray(r.coords)
                        if i and abs(shapely.area(shapely.polygons(r))) * 111.2 ** 2 * c < L["area"] / 2: continue
                        e = enc(dense(r, L["sub"], L["dens"]), L["q"])
                        if e: res[l][k].append(e); npt[l] += len(r)
    return {l: dict(v) for l, v in res.items()}, npt


def pack(items):
    o = bytearray(); vi(len(items), o)
    for a, b, rings in items:
        vi(a, o); vi(b, o); vi(len(rings), o)
        for r in rings: o += r
    return gzip.compress(bytes(o), 9, mtime=0)


def natural_earth(ne, out):
    import shapefile
    rd = lambda n: shapefile.Reader(os.path.join(ne, n), encoding="utf-8")
    def lines(name, meta, tol=.0015):
        it = []
        for sr in rd(name).iterShapeRecords():
            m = meta(sr.record)
            if m is None or not sr.shape.points: continue
            pr = list(sr.shape.parts) + [len(sr.shape.points)]
            for a, z in zip(pr, pr[1:]):
                ln = shapely.simplify(shapely.linestrings(sr.shape.points[a:z]), tol) if z - a > 1 else None
                r = enc(np.asarray(ln.coords), 10000, False) if ln is not None else None
                if r: it.append((*m, [r]))
        return it
    solid = ("International boundary (verify)",)
    B = lines("ne_10m_admin_0_boundary_lines_land", lambda r: None if r["FEATURECLA"] == "Overlay limit" else (0, 0 if r["FEATURECLA"] in solid else 1))
    # every class counts: in the US, Canada, China, India, Russia and the UK many real province borders are filed as "statistical" ones.
    # Joined into long lines per country and zoom, so dashes run on evenly; RUS mixes two zooms along single borders, so it gets one.
    byc = collections.defaultdict(list); P = []
    for sr in rd("ne_10m_admin_1_states_provinces_lines").iterShapeRecords():
        if not sr.shape.points: continue
        a = sr.record["ADM0_A3"]; pr = list(sr.shape.parts) + [len(sr.shape.points)]
        byc[a, 4.7 if a == "RUS" else sr.record["MIN_ZOOM"] or 8] += [shapely.linestrings(sr.shape.points[b:e]) for b, e in zip(pr, pr[1:]) if e - b > 1]
    for (a, z), ls in sorted(byc.items()):
        for ln in shapely.get_parts(shapely.line_merge(shapely.multilinestrings(ls))):
            r = enc(np.asarray(shapely.simplify(ln, .0015).coords), 10000, False)
            if r: P.append((int(round(z * 10)), 0, [r]))
    lakes = []; big = []
    for sr in rd("ne_10m_lakes").iterShapeRecords():
        g = shapely.make_valid(shapely.geometry.shape(sr.shape.__geo_interface__)); rk = sr.record["scalerank"]
        for p in polys(shapely.simplify(g, .0015)):
            p = shapely.geometry.polygon.orient(p); rs = [enc(np.asarray(r.coords), 10000) for r in [p.exterior, *p.interiors]]
            if rs[0]: lakes.append((rk, 0, [r for r in rs if r]))
        if rk <= 1:
            for p in polys(shapely.simplify(g, .03)):
                if shapely.area(p) > .02: big.append([np.round(np.asarray(p.exterior.coords), 2).tolist()])   # islands left out at this size
    for n, it in (("borders", B), ("states", P), ("lakes", lakes)): open(f"{out}/{n}.bin.gz", "wb").write(pack(it)); print(n, len(it), os.path.getsize(f"{out}/{n}.bin.gz"))
    C = []
    for r in rd("ne_10m_populated_places").iterRecords():
        if r["FEATURECLA"] in ("Historic place", "Scientific station", "Meteorological Station") : continue
        C.append([r["NAME"], round(r["LATITUDE"], 3), round(r["LONGITUDE"], 3), r["MIN_ZOOM"], max(0, r["POP_MAX"]), 2 if r["FEATURECLA"] == "Admin-0 capital" else 1 if "capital" in r["FEATURECLA"] else 0])
    C.sort(key=lambda c: (c[3], -c[4])); json.dump(C, open(f"{out}/cities.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); print("cities", len(C))
    return big


def main(shp, ne, out):
    t = time.time(); os.makedirs(out, exist_ok=True); idx = sorted(shp_index(shp), key=lambda x: -x[1]); print("polygons", len(idx), "bytes", sum(n for _, n in idx))
    jobs = [[o] for o, _ in idx[:60]] + [[o for o, _ in idx[60 + k::150]] for k in range(150)]
    cells = {l: collections.defaultdict(list) for l in LEVELS}; npt = collections.Counter()
    with ProcessPoolExecutor(14) as ex:
        for r, n in ex.map(work, [(shp, j) for j in jobs]):
            npt += n
            for l in r:
                for k, v in r[l].items(): cells[l][k] += v
    print("points", dict(npt), f"{time.time() - t:.0f} s")
    exist = {}
    for l, L in LEVELS.items():
        files = collections.defaultdict(list); m = L["file"] // L["sub"]
        for (ix, iy), rings in sorted(cells[l].items()): files[(ix // m, iy // m) if l > 1 else (0, 0)].append((ix, iy, rings))
        tot = 0; names = []
        for (fx, fy), it in files.items():
            coast = len(it) != m * m or any(r[2] != [full(r[0], r[1], L)] for r in it)
            if l > 1 and not coast: continue
            d = pack(it); tot += len(d); names.append(f"{fx}_{fy}")
            open(f"{out}/{'land1' if l == 1 else f'L{l}_{fx}_{fy}'}.bin.gz", "wb").write(d)
            if len(d) > 6e5: print("  large", l, fx, fy, len(d))
        exist[l] = names; print("L", l, "files", len(names), "MB", round(tot / 1e6, 2))
    big = natural_earth(ne, out)
    json.dump({"q": {l: L["q"] for l, L in LEVELS.items()}, "L2": exist[2], "L3": exist[3], "lakes": big}, open(f"{out}/index.json", "w"), separators=(",", ":"))
    print("index", os.path.getsize(f"{out}/index.json"), f"{time.time() - t:.0f} s")


if __name__ == "__main__":
    if sys.argv[1] == "ne": natural_earth(*sys.argv[2:4])      # only the Natural Earth layers
    else: main(*sys.argv[1:4])
