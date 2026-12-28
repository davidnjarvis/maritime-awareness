"""data/eez.js, the "EEZ boundaries" menu.
usage: python build_eez.py <eez.zip or folder/file prefix of eez.shp> <repo> [--check]
Source: Flanders Marine Institute (2023), Maritime Boundaries Geodatabase: Exclusive Economic Zones (200NM), version 12,
https://doi.org/10.14284/632 (CC BY 4.0). The shapefile comes from https://www.marineregions.org/downloads.php, or from their
open map service (118 MB):
  https://geo.vliz.be/geoserver/MarineRegions/wfs?service=WFS&version=1.0.0&request=GetFeature&typeName=eez&outputFormat=SHAPE-ZIP
--check compares with the file in the repository and writes nothing. Needs numpy, shapely, pyshp.

Written again in December 2026 because the first version of this script was lost. Checked against the published file: all
names, groups and boxes are the same, and 281 of 285 outlines; the other four differ by at most 0.07 % of their area.
Format: per zone, base64 of little-endian int16 pairs (latitude, longitude) in 1/100 degree; latitude 32767 ends a ring and
32766 ends a polygon. The first ring of a polygon is its outline, the others are holes."""
import base64, io, json, sys, zipfile
import numpy as np, shapefile, shapely

TOL, HOLE, SMALL = .05, .5, .01      # simplification (degrees); smallest hole and smallest extra part kept (square degrees)
LAST = "Overlapping claims and joint regimes"


def reader(src):
    if src.endswith(".zip"):
        z = zipfile.ZipFile(src); b = next(n for n in z.namelist() if n.endswith(".shp"))[:-4]
        return shapefile.Reader(**{k: io.BytesIO(z.read(f"{b}.{k}")) for k in ("shp", "shx", "dbf")}, encoding="latin1")
    return shapefile.Reader(src, encoding="latin1")


def zone(a):
    pts, parts = a; pts = np.asarray(pts); rings = [r for r in np.split(pts, parts[1:]) if len(r) > 3]
    polys, holes = [], []
    for r in rings:
        x, y = (r - r[0]).T; (polys if np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]) < 0 else holes).append(r)      # outlines run clockwise in a shapefile
    P = [shapely.Polygon(r) for r in polys]; H = [[] for _ in P]
    for h in holes:
        q = shapely.Polygon(h)
        if q.area < HOLE: continue
        p = shapely.points(h[0]); k = [i for i, g in enumerate(P) if g.intersects(p)]
        if k: H[min(k, key=lambda i: P[i].area)].append(h)
    return P, H


def encode(P, H):
    G = [shapely.Polygon(p.exterior.coords, h).simplify(TOL, preserve_topology=True) for p, h in zip(P, H)]
    big = max(G, key=lambda g: g.area); G = [g for g in G if g is big or g.area >= SMALL]; out = []
    for g in G:
        for r in [g.exterior, *g.interiors]: out += np.rint(np.asarray(r.coords)[:, ::-1] * 100).astype(int).tolist() + [[32767, 32767]]
        out.append([32766, 32766])
    b = shapely.total_bounds(G)
    return base64.b64encode(np.asarray(out, "<i2").tobytes()).decode(), [round(float(v), 2) for v in (b[1], b[0], b[3], b[2])]


def build(src):
    areas = []
    for sr in reader(src).iterShapeRecords():
        r = sr.record.as_dict(); s = sr.shape; g, bbox = encode(*zone((s.points, list(s.parts))))
        areas.append(dict(name=r["geoname"], type=r["pol_type"], sov=[v for v in (r["sovereign1"], r["sovereign2"], r["sovereign3"]) if v], ter=r["territory1"], iso=r["iso_sov1"],
                          km2=int(r["area_km2"]), bbox=bbox, g=g))
    g = {}
    for i, a in enumerate(areas):
        g.setdefault(a["sov"][0] if a["type"] == "200NM" else LAST, []).append(i)
    names = sorted(k for k in g if k != LAST) + [LAST]
    return dict(source="Flanders Marine Institute (2023). Maritime Boundaries Geodatabase: Exclusive Economic Zones (200NM), version 12. https://doi.org/10.14284/632",
                licence="CC BY 4.0", tolerance_deg=TOL, groups=[dict(name=n, areas=g[n]) for n in names], areas=areas)


def shapes(g):
    a = np.frombuffer(base64.b64decode(g), "<i2").reshape(-1, 2); P, p, r = [], [], []
    for la, lo in a.tolist():
        if la == 32767: p.append(r); r = []
        elif la == 32766: P.append(shapely.Polygon(p[0], [h for h in p[1:] if len(h) > 3])); p = []
        else: r.append((lo / 100, la / 100))
    return P


def check(new, old):
    for k in ("groups", "source", "licence", "tolerance_deg"): print(k, "same" if new[k] == old[k] else "DIFFERENT")
    for k in ("name", "type", "sov", "ter", "iso", "km2", "bbox"):
        d = [(a[k], b[k]) for a, b in zip(new["areas"], old["areas"]) if a[k] != b[k]]; print(k, "same" if not d else f"DIFFERENT in {len(d)}: {d[:3]}")
    same = sum(a["g"] == b["g"] for a, b in zip(new["areas"], old["areas"])); print("outlines identical:", same, "of", len(old["areas"]))
    w = []
    for a, b in zip(new["areas"], old["areas"]):
        if a["g"] == b["g"]: continue
        x, y = shapes(a["g"]), shapes(b["g"]); u, v = (shapely.union_all(shapely.make_valid(q)) for q in (x, y))
        w.append((round(u.symmetric_difference(v).area / v.area, 5), a["name"], len(x), len(y), sum(len(p.interiors) for p in x), sum(len(p.interiors) for p in y), len(a["g"]), len(b["g"])))
    for r in sorted(w, reverse=True)[:12]: print(*r)
    if w: print("largest difference", max(w)[0], "of a zone's area")


if __name__ == "__main__":
    src, repo = sys.argv[1:3]; p = repo + "/data/eez.js"; D = build(src)
    if "--check" in sys.argv:
        s = open(p, encoding="utf-8").read(); check(D, json.loads(s[s.index("=") + 1:s.rindex("}") + 1])); sys.exit()
    s = "window.EEZ_DATA=" + json.dumps(D, separators=(",", ":"), ensure_ascii=False) + ";\n"
    open(p, "w", encoding="utf-8", newline="\n").write(s); print(p, len(s), "bytes")
