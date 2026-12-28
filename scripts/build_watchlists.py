"""data/watchlist.js, the "Watchlist" panel: ships GLASS heard that match the OFAC list or went dark, and the EEZs they touched.
usage: python build_watchlists.py <sdn.xml> <repo> [--check]
  sdn.xml   the US Treasury OFAC SDN list, https://www.treasury.gov/ofac/downloads/sdn.xml (US government work)
  <repo>    this repository; reads data/ (ship tracks) and data/eez.js, writes data/watchlist.js
--check compares with the file in the repository and writes nothing. Needs numpy and shapely.

Written again in December 2026 because the first version of this script was lost (see scripts/README.md for how close it comes).
Not rebuilt: the Combined IUU Fishing Vessel List and the NGA piracy reports. The published file never held either; the
viewer still understands them (item keys "u" and "p").

How a ship is matched, strongest first; each match says how it was made ("how"):
  IMO        the IMO numbers are equal
  MMSI       the MMSIs are equal (never for split tracks of shared or default MMSIs)
  name+call  same name and same call sign
  name       same name only (six characters or more). THIS IS NOT A SANCTIONS MATCH: many ships share a name. The viewer shows it as "Same name only",
             never as "Sanctioned", and leaves it out of the counts. Anything else that reads this file must do the same.
An MMSI or name match is dropped when both sides have an IMO number and the numbers differ.

Item: i = ship number; s = OFAC matches; d = dark gaps; z = EEZs: [zone, first time, last time, fixes inside, hops tested that
touch it, 1 = passed through / 0 = stayed]. Times are seconds after the manifest's t0."""
import base64, datetime, json, math, os, re, sys
import xml.etree.ElementTree as ET
import numpy as np, shapely
from viewer_data import load

R = 6371.0
RULE = dict(dark=dict(min_days=3.0, max_days=30.0, min_km=500.0, max_kn=25.0, min_cover=.7), pir_km=100.0, pir_h=24, seg_km=50.0)
STAY_H, STAY_KM = 6, 30
DEFAULT_MMSI = {0, 1, 1193046, 999999999, 777777777, 525123456, 123456789, 111111111, 100000000}
PREFIX = re.compile(r"^(M ?V|M ?T|M ?S|S ?S|F ?V|MOTOR VESSEL|MOTOR TANKER)\s+")


def norm(s):
    s = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", (s or "").upper().replace("/", ""))).strip()
    return PREFIX.sub("", s)


def read_sdn(p):
    t = ET.parse(p).getroot(); ns = t.tag[:t.tag.index("}") + 1]; x = lambda e, k: (e.findtext("/".join(ns + q for q in k.split("/"))) or "").strip()
    out = []
    for e in t.iter(ns + "sdnEntry"):
        if x(e, "sdnType") != "Vessel": continue
        ids = [(x(q, "idType"), x(q, "idNumber")) for q in e.iter(ns + "id")]
        imo = next((m[0] for k, v in ids for m in [re.search(r"\b\d{7}\b", v)] if m and "IMO" in v.upper()), None)
        mmsi = next((int(m[0]) for k, v in ids for m in [re.search(r"\b\d{9}\b", v)] if m and "MMSI" in (k + v).upper()), None)
        out.append(dict(nm=x(e, "lastName"), uid=int(x(e, "uid")), prog=[q.text for q in e.iter(ns + "program")], vt=x(e, "vesselInfo/vesselType"),
                        fl=x(e, "vesselInfo/vesselFlag"), imo=imo, mmsi=mmsi, call=norm(x(e, "vesselInfo/callSign")), names=[x(e, "lastName")] + [x(q, "lastName") for q in e.iter(ns + "aka")]))
    return next(q.text for q in t.iter(ns + "Publish_Date")), out


def match(ships, V):
    by = {"imo": {}, "mmsi": {}, "name": {}}
    for k, v in enumerate(V):
        if v["imo"]: by["imo"].setdefault(v["imo"], []).append(k)
        if v["mmsi"]: by["mmsi"].setdefault(v["mmsi"], []).append(k)
        for n in {norm(n) for n in v["names"]}:
            if len(n) >= 6: by["name"].setdefault(n, []).append(k)
    res = {}
    for i, (mm, name, _, split, call, imo) in enumerate(ships):
        imo = str(imo or ""); imo = imo if re.fullmatch(r"\d{7}", imo) else ""; got = {}
        for k in by["imo"].get(imo, []): got.setdefault(k, "IMO")
        weak = [(k, "MMSI") for k in ([] if split else by["mmsi"].get(int(mm), []))]
        weak += [(k, "name+call" if call and norm(call) == V[k]["call"] else "name") for k in by["name"].get(norm(name), [])]
        for k, how in weak:
            if not (imo and V[k]["imo"] and imo != V[k]["imo"]): got.setdefault(k, how)
        if got: res[i] = [dict(how=h, **{q: V[k][q] for q in ("nm", "uid", "prog", "vt", "fl", "imo", "mmsi")}) for k, h in sorted(got.items())]
    return res


def km(la1, lo1, la2, lo2):
    a, b = np.radians(la1), np.radians(la2)
    return 2 * R * np.arcsin(np.sqrt(np.clip(np.sin((b - a) / 2) ** 2 + np.cos(a) * np.cos(b) * np.sin(np.radians(lo2 - lo1) / 2) ** 2, 0, 1)))


def dark_gaps(D, la, lo):
    """the rule of the Insights "Dark ships" tab (build_insights.py), for every ship: {ship: [(fix before, fix after), ...]}"""
    r = RULE["dark"]; T, st, n = D.t, D.start, len(D.ships); day = (T + D.t0) // 86400; own = np.repeat(np.arange(n), np.diff(st))
    cell = lambda a, o: (int((a + 90) // 2), int((o + 180) // 2) % 180)
    c2 = np.floor((la + 90) / 2).astype(np.int64) * 180 + np.floor((lo + 180) / 2).astype(np.int64) % 180
    kk, inv = np.unique(day * 100000 + c2, return_inverse=True); others = dict(zip(kk.tolist(), np.bincount(np.unique(inv * n + own) // n).tolist()))
    dt = np.diff(T); same = own[1:] == own[:-1]; j = np.flatnonzero(same & (dt >= r["min_days"] * 86400) & (dt <= r["max_days"] * 86400))
    d = km(la[j], lo[j], la[j + 1], lo[j + 1]); ok = (d >= r["min_km"]) & (d / 1.852 / (dt[j] / 3600) <= r["max_kn"]); out = {}
    for j in j[ok].tolist():
        i = int(own[j]); s = D.ships[i]; mm = int(s[0]); a, b = st[i], st[i + 1]
        if s[3] or mm in DEFAULT_MMSI or not 100000000 <= mm <= 799999999 or b - a < 8: continue
        ti = T[a:b]
        if np.sum((ti >= T[j] - 172800) & (ti <= T[j])) < 3 or np.sum((ti >= T[j + 1]) & (ti <= T[j + 1] + 172800)) < 3: continue
        days = range(int(day[j]) + 1, int(day[j + 1])); hit = 0
        if not days: continue
        p, q = (np.array([math.cos(y) * math.cos(x), math.cos(y) * math.sin(x), math.sin(y)]) for y, x in ((math.radians(la[k]), math.radians(lo[k])) for k in (j, j + 1)))
        w = math.acos(max(-1, min(1, float(p @ q))))
        for dd in days:
            f = min(1, max(0, ((dd + .5) * 86400 - T[j] - D.t0) / (T[j + 1] - T[j]))); v = (math.sin((1 - f) * w) * p + math.sin(f * w) * q) / math.sin(w)
            y, x = cell(math.degrees(math.atan2(v[2], math.hypot(v[0], v[1]))), math.degrees(math.atan2(v[1], v[0])))
            hit += sum(others.get(dd * 100000 + (y + e) * 180 + (x + g) % 180, 0) for e in (-1, 0, 1) if 0 <= y + e < 90 for g in (-1, 0, 1)) >= 3
        if hit / len(days) >= r["min_cover"]: out.setdefault(i, []).append((j, j + 1))
    return out


class Zones:
    def __init__(self, repo):
        s = open(repo + "/data/eez.js", encoding="utf-8").read(); A = json.loads(s[s.index("=") + 1:s.rindex("}") + 1])["areas"]; self.g, self.a = [], []
        for k, z in enumerate(A):
            p, r = [], []
            for y, x in np.frombuffer(base64.b64decode(z["g"]), "<i2").reshape(-1, 2).tolist():
                if y == 32767: p.append(r); r = []
                elif y == 32766:
                    q = shapely.make_valid(shapely.Polygon(p[0], [h for h in p[1:] if len(h) > 3])); self.g.append(q); self.a.append(k); p = []
                else: r.append((x / 100, y / 100))
        self.a = np.array(self.a); self.t = shapely.STRtree(self.g)

    def of(self, geoms):
        """pairs (index of the geometry, zone), each once"""
        q = self.t.query(geoms, predicate="intersects"); return np.unique(np.c_[q[0], self.a[q[1]]], axis=0)


def paths(la, lo, j):
    """the straight stretch from fix j to fix j+1, cut in two at the 180 degree line"""
    a, b = np.c_[lo[j], la[j]], np.c_[lo[j + 1], la[j + 1]]; w = np.where(np.abs(b[:, 0] - a[:, 0]) > 180, np.sign(a[:, 0]) * 360, 0); out = np.array(shapely.linestrings(np.stack([a, b + np.c_[w, 0 * w]], 1)))
    for k in np.flatnonzero(w):
        s = shapely.linestrings([a[k], b[k] + [w[k], 0]]); t = shapely.transform(s, lambda v, d=w[k]: v - [d, 0]); out[k] = shapely.multilinestrings([s, t])
    return out


def visits(Z, D, la, lo, ships):
    out = {i: [] for i in ships}
    f = np.concatenate([np.arange(D.start[i], D.start[i + 1]) for i in ships]); own = np.repeat(ships, [D.start[i + 1] - D.start[i] for i in ships])
    inside = {}
    for k, z in Z.of(shapely.points(lo[f], la[f])).tolist(): inside.setdefault((int(own[k]), z), []).append(int(f[k]))
    zs = {}
    for (i, z), v in inside.items():
        for k in v: zs.setdefault(k, set()).add(z)
    last = set((D.start[1:] - 1).tolist()); h = np.array([k for k in f.tolist() if k not in last]); d = km(la[h], lo[h], la[h + 1], lo[h + 1])
    h = h[[x > RULE["seg_km"] or zs.get(k) != zs.get(k + 1) for k, x in zip(h.tolist(), d)]]; who = np.searchsorted(D.start, h, "right") - 1; touch = {}
    for k, z in Z.of(paths(la, lo, h)).tolist(): touch.setdefault((int(who[k]), z), []).append(int(h[k]))
    for key in set(inside) | set(touch):
        i, z = key; a, b = sorted(inside.get(key, [])), touch.get(key, []); t = D.t[a + b + [k + 1 for k in b]]; stay = 0
        for p, q in zip(a, a[1:]):
            if q == p + 1 and D.t[q] - D.t[p] > STAY_H * 3600 and km(la[p], lo[p], la[q], lo[q]) < STAY_KM: stay = 1; break
        out[i].append([z, int(t.min()), int(t.max()), len(a), len(b), 1 - stay])
    for v in out.values(): v.sort(key=lambda q: (q[1], -q[3]))
    return out


def build(sdn, repo):
    D = load(repo); la, lo = D.lat / 1e5, D.lon / 1e5; date, V = read_sdn(sdn); S = match(D.ships, V); G = dark_gaps(D, la, lo); Z = Zones(repo); ids = sorted(set(S) | set(G)); W = visits(Z, D, la, lo, ids)
    j = np.array([a for v in G.values() for a, _ in v]); gz = {}
    for k, z in Z.of(paths(la, lo, j)).tolist(): gz.setdefault(int(j[k]), []).append(z)
    items = []
    for i in ids:
        near = {z for a, _ in G.get(i, []) for z in gz.get(a, [])}      # a ship listed only for its dark gaps: just the zones those touched
        it = dict(i=i, z=W[i] if i in S else [v for v in W[i] if v[0] in near])
        if i in S: it["s"] = S[i]
        if i in G:
            it["d"] = [dict(t0=int(D.t[a]), t1=int(D.t[b]), h=round(int(D.t[b] - D.t[a]) / 3600, 1), km=round(float(km(la[a], lo[a], la[b], lo[b]))), z=gz.get(a, []),
                            a=[round(float(la[a]), 2), round(float(lo[a]), 2)], b=[round(float(la[b]), 2), round(float(lo[b]), 2)]) for a, b in G[i]]
        items.append(it)
    src = dict(
        s=dict(name="US Treasury OFAC Specially Designated Nationals (SDN) list, vessel entries", date=date, n=len(V), url="https://ofac.treasury.gov/specially-designated-nationals-and-blocked-persons-list-sdn-human-readable-lists",
               terms="US government work, no copyright in the US (17 U.S.C. 105); the official list is the one published by OFAC."),
        u=dict(name="Combined IUU Fishing Vessel List (TMT)", date=None, n=0, url="https://iuu-vessels.org/", terms="Not included: the list has to be downloaded by hand from iuu-vessels.org (it asks who is downloading)."),
        d=dict(name="Dark gaps found in the GLASS data by this viewer (Insights rule)", n=sum(map(len, G.values())), date=None, url=None, terms="Derived here."),
        p=dict(name="NGA Anti-Shipping Activity Messages (ASAM)", n=0, date=None, url="https://msi.nga.mil/Piracy", terms="Not included: the NGA service was unavailable when this file was built."))
    return dict(built=datetime.date.today().isoformat(), period=[int(D.t.min()), int(D.t.max())], sources=src, items=items, rule=RULE)


def check(new, old):
    for k in ("period", "sources", "rule"): print(k, "same" if new[k] == old[k] else f"DIFFERENT {new[k]} / {old[k]}")
    a, b = ({x["i"]: x for x in q["items"]} for q in (new, old)); print("ships", len(a), "new,", len(b), "published,", len(set(a) & set(b)), "in both")
    m = lambda q: {(i, e["uid"], e["how"]) for i, x in q.items() for e in x.get("s", [])}; p, q = m(a), m(b); print("OFAC matches", len(p), "new,", len(q), "published,", len(p & q), "in both"); print("  only new", sorted(p - q)[:8]); print("  only published", sorted(q - p)[:8])
    e = [(x, y) for i in set(a) & set(b) for x in a[i].get("s", []) for y in b[i].get("s", []) if x["uid"] == y["uid"]]; bad = [(x, y) for x, y in e if x != y]; print("  entries identical", len(e) - len(bad), "of", len(e), bad[:2])
    g = lambda q: {(i, d["t0"], d["t1"]): d for i, x in q.items() for d in x.get("d", [])}; p, q = g(a), g(b); c = set(p) & set(q); print("dark gaps", len(p), "new,", len(q), "published,", len(c), "in both; same zones", sum(set(p[k]["z"]) == set(q[k]["z"]) for k in c)); bad = [(p[k], q[k]) for k in c if {**p[k], "z": 0} != {**q[k], "z": 0}]; print("  other fields differ in", len(bad), bad[:2])
    z = lambda q: {(i, v[0]): v for i, x in q.items() for v in x["z"]}; p, q = z(a), z(b); c = set(p) & set(q); print("ship-zone pairs", len(p), "new,", len(q), "published,", len(c), "in both")
    for n, k in enumerate(("zone", "first", "last", "fixes inside", "hops", "passed")):
        bad = [(x, p[x], q[x]) for x in c if p[x][n] != q[x][n]]; print("  ", k, "differs in", len(bad), bad[:2])


if __name__ == "__main__":
    sdn, repo = sys.argv[1:3]; p = repo + "/data/watchlist.js"; D = build(sdn, repo)
    if "--check" in sys.argv:
        s = open(p, encoding="utf-8").read(); check(D, json.loads(s[s.index("=") + 1:s.rindex("}") + 1])); sys.exit()
    s = "window.WATCHLIST=" + json.dumps(D, separators=(",", ":"), ensure_ascii=False) + ";\n"
    open(p, "w", encoding="utf-8", newline="\n").write(s); print(p, len(s), "bytes")
