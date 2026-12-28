"""Findings mined from the GLASS data for the viewer's Insights panel.

Usage: python build_insights.py "<output folder>"
Needs numpy, pandas, pyshp and shapely, plus these files in <output folder>:
  viewer/data/ais_data.js, viewer/data/iss_track.js, shipping_lanes/src/Shipping_Lanes_v1.geojson,
  sea_routes/naturalearth/ne_10m_geography_marine_polys.zip and ne_50m_admin_0_countries.zip
Writes viewer/data/insights.js (loaded only when the panel is first opened) and insights/insights_summary.json.
All three findings use the ship fixes exactly as the viewer holds them (one per ship per 10 minutes at most,
outliers removed).

1. Signal clashes. Collided AIS frames fail their CRC and were thrown away on board, so they cannot be counted
   directly. What can be measured is how many of the ships that were there the payload actually heard:
     - Time is cut into 10-minute windows. For each window in which the receiver produced CRC-verified raw data
       (AIVDM; Processed and Data Log fixes are not used), the ISS ground point is taken from the viewer's track.
     - heard = distinct ships with a fix in that window within FOOT_KM of the ground point.
     - known = distinct ships with a fix anywhere within FOOT_KM of that ground point at any time that UTC day,
       heard on any pass. These ships were there and transmitting that day.
     - pass yield = heard / known, summed over the windows whose ground point falls in each CELL-degree cell
       (windows with known >= MIN_KNOWN; cells with >= MIN_WIN windows).
   Over open ocean about half of the day's known ships are heard on any one pass. Where the yield collapses, the
   payload was hearing too many transmitters at once: the frames overlapped and failed their CRC. Strong radio
   interference on the AIS channels would look the same, and the data cannot tell the two apart. The clash index
   of a cell is 1 - yield / the median yield of all cells (0 = typical, 1 = nothing heard).
2. Dark ships. A ship "goes dark" when, between two of its fixes,
     - DARK_MIN_DAYS to DARK_MAX_DAYS pass with no fix from it,
     - it reappears at least DARK_MIN_KM away, at an average speed it could sail (<= DARK_MAX_KN),
     - it was being heard normally on both sides (>= 3 fixes in the 2 days before and in the 2 days after),
     - and the payload WAS hearing other ships where it should have been. For each whole day of the gap, its
       expected position (constant speed along the great circle between the two fixes) must have fixes from
       at least 3 other ships that day in the same or a neighbouring 2-degree cell. At least DARK_MIN_COVER of
       the days must pass. This throws out gaps caused by days without data, by routes around land, and by the
       low-yield seas of finding 1.
   Shared or default MMSIs (tracks split by the cleaning, or MMSIs outside 100000000-799999999 or on the
   default list) are left out: their gaps are identity mix-ups, not ships going quiet.
3. Busiest sea lanes. Distinct ships (tracks) with a fix in each 1-degree cell over the whole period, all sources.
   Hotspots are picked by non-maximum suppression (none within HOT_SEP degrees of a busier one), named from the
   Natural Earth marine areas and countries, and matched to the nearest lane of the "Shipping lanes" menu.
   These are the busiest lanes as GLASS heard them: the seas of finding 1 are under-counted.
"""
import sys, os, json, base64, io, zipfile, math, time
import numpy as np
import pandas as pd

FOOT_KM = 1500.0            # well inside the ~2,230 km radio horizon at ISS height
CELL = 5
MIN_KNOWN = 10
MIN_WIN = 12
DARK_MIN_DAYS, DARK_MAX_DAYS = 3.0, 30.0
DARK_MIN_KM = 500.0
DARK_MAX_KN = 25.0
DARK_MIN_COVER = 0.7
DARK_LIST = 60
DENS_MIN_SHIPS = 5
HOT_SEP = 4.0
HOT_N = 20
CLASH_LIST = 12
DEFAULT_MMSI = {0, 1, 1193046, 999999999, 777777777, 525123456, 123456789, 111111111, 100000000}
R = 6371.0


def unb64(s, dt):
    return np.frombuffer(base64.b64decode(s), dtype=dt)


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode()


def load_js(p):
    s = open(p, encoding="utf-8").read()
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def xyz(la, lo):
    a = np.radians(la); o = np.radians(lo)
    return np.stack([np.cos(a) * np.cos(o), np.cos(a) * np.sin(o), np.sin(a)], -1)


def gc_km(la1, lo1, la2, lo2):
    a1, a2 = np.radians(la1), np.radians(la2)
    d = np.sin((a2 - a1) / 2) ** 2 + np.cos(a1) * np.cos(a2) * np.sin(np.radians(lo2 - lo1) / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(np.clip(d, 0, 1)))


def gc_point(la1, lo1, la2, lo2, f):
    p1, p2 = xyz(la1, lo1), xyz(la2, lo2)
    w = math.acos(max(-1.0, min(1.0, float(p1 @ p2))))
    if w < 1e-9:
        return la1, lo1
    p = (math.sin((1 - f) * w) * p1 + math.sin(f * w) * p2) / math.sin(w)
    return math.degrees(math.atan2(p[2], math.hypot(p[0], p[1]))), math.degrees(math.atan2(p[1], p[0]))


def cell2(la, lo):
    return (np.floor((np.asarray(la) + 90) / 2).astype(np.int64) * 180 + np.floor((np.asarray(lo) + 180) / 2).astype(np.int64) % 180)


class Namer:
    """'<marine area>' or '<marine area> off <country>' from Natural Earth (public domain)."""
    def __init__(self, ne):
        import shapefile
        from shapely.geometry import shape
        from shapely.strtree import STRtree
        def read(zname, base, field):
            z = zipfile.ZipFile(os.path.join(ne, zname))
            rd = shapefile.Reader(shp=io.BytesIO(z.read(base + ".shp")), dbf=io.BytesIO(z.read(base + ".dbf")), encoding="utf-8")
            g, n = [], []
            for sr in rd.iterShapeRecords():
                try:
                    g.append(shape(sr.shape.__geo_interface__)); n.append(sr.record[field])
                except Exception:
                    pass
            return g, n, STRtree(g)
        self.mg, self.mn, self.mt = read("ne_10m_geography_marine_polys.zip", "ne_10m_geography_marine_polys", "name")
        self.ma = [g.area for g in self.mg]
        self.cg, self.cn, self.ct = read("ne_50m_admin_0_countries.zip", "ne_50m_admin_0_countries", "NAME")

    @staticmethod
    def tidy(s):
        return s.title().replace(" Of ", " of ") if s.isupper() else s

    def __call__(self, la, lo):
        from shapely.geometry import Point
        p = Point(lo, la)
        hits = [h for h in self.mt.query(p) if self.mg[h].covers(p)]
        if hits:
            sea = self.tidy(self.mn[min(hits, key=lambda h: self.ma[h])])
        else:
            h = self.mt.nearest(p); sea = self.tidy(self.mn[h]) if self.mg[h].distance(p) < 3 else ""
        h = self.ct.nearest(p)
        dkm = self.cg[h].distance(p) * 111.0 * max(0.3, math.cos(math.radians(la)))
        country = self.cn[h]
        if dkm < 1 and not sea:
            return country
        if dkm < 350:
            return (sea + " off " if sea else "off ") + country
        return sea or "open ocean"


def main(out):
    t_start = time.time()
    D = load_js(os.path.join(out, "viewer", "data", "ais_data.js"))
    T0 = D["t0"]
    START = unb64(D["start"], np.uint32).astype(np.int64)
    T = unb64(D["t"], np.uint32).astype(np.int64)
    LAT = unb64(D["lat"], np.float32).astype(np.float64)
    LON = unb64(D["lon"], np.float32).astype(np.float64)
    SRC = unb64(D["src"], np.uint8)
    ships = D["ships"]; NS = len(ships)
    ship_of = np.repeat(np.arange(NS), np.diff(START))
    day = (T + T0) // 86400
    name = Namer(os.path.join(out, "sea_routes", "naturalearth"))
    I = load_js(os.path.join(out, "viewer", "data", "iss_track.js"))
    ila = unb64(I["lat"], np.float32); ilo = unb64(I["lon"], np.float32); it0, istep = I["t0_unix"], I["step"]

    # ---------------- 1. signal clashes: pass yield = heard on the pass / known in the footprint that day
    m = SRC == 0
    tt = T[m] + T0; o = np.argsort(tt, kind="stable")
    tt = tt[o]; sh = ship_of[m][o]; P = xyz(LAT[m][o], LON[m][o])
    w = tt // 600; dd = tt // 86400
    wu, wst = np.unique(w, return_index=True); wen = np.r_[wst[1:], len(w)]
    du, dst = np.unique(dd, return_index=True); den = np.r_[dst[1:], len(dd)]
    dmap = {int(d): (a, b) for d, a, b in zip(du, dst, den)}
    cosR = math.cos(FOOT_KM / R)
    rows = []
    for wi, a, b in zip(wu, wst, wen):
        k = int(round((wi * 600 + 300 - it0) / istep))
        if k < 0 or k >= len(ila) or ila[k] > 900:
            continue
        s = xyz(float(ila[k]), float(ilo[k]))
        heard = len(np.unique(sh[a:b][P[a:b] @ s >= cosR]))
        da, db = dmap[int(wi * 600 // 86400)]
        known = len(np.unique(sh[da:db][P[da:db] @ s >= cosR]))
        rows.append((int(wi), float(ila[k]), float(ilo[k]), heard, known))
    W = pd.DataFrame(rows, columns=["w", "la", "lo", "H", "K"])
    Wk = W[W.K >= MIN_KNOWN].copy()
    Wk["r"] = np.floor((Wk.la + 90) / CELL).astype(int); Wk["c"] = (np.floor((Wk.lo + 180) / CELL).astype(int)) % (360 // CELL)
    G = Wk.groupby(["r", "c"]).agg(n=("H", "size"), H=("H", "sum"), K=("K", "sum"), Kmed=("K", "median"), Hmed=("H", "median")).reset_index()
    G = G[G.n >= MIN_WIN].copy()
    G["y"] = G.H / G.K
    y_ref = float(G.y.median())
    G["idx"] = (1 - G.y / y_ref).clip(lower=0, upper=1)
    # the busiest pass (most known ships) in each cell, for "fly to"
    best = Wk.sort_values("K", ascending=False).drop_duplicates(["r", "c"]).set_index(["r", "c"])
    cells = []
    for _, r in G.iterrows():
        b = best.loc[(r.r, r.c)]
        cells.append(dict(r=int(r.r), c=int(r.c), n=int(r.n), y=round(float(r.y), 3), idx=round(float(r.idx), 3),
                          kmed=int(r.Kmed), hmed=int(r.Hmed), t=int(b.w * 600 + 300 - T0), la=round(float(b.la), 2), lo=round(float(b.lo), 2),
                          bh=int(b.H), bk=int(b.K)))
    # worst areas: highest clash index, none within 12 degrees of a worse one
    worst = []
    for c in sorted(cells, key=lambda c: (-c["idx"], -c["kmed"])):
        la = c["r"] * CELL - 90 + CELL / 2; lo = c["c"] * CELL - 180 + CELL / 2
        if c["idx"] < 0.5:
            break
        if any(abs(la - x["lat"]) < 12 and min(abs(lo - x["lon"]), 360 - abs(lo - x["lon"])) < 12 / max(0.4, math.cos(math.radians(la))) for x in worst):
            continue
        worst.append(dict(c, lat=la, lon=lo, area=name(la, lo)))
        if len(worst) >= CLASH_LIST:
            break
    yb = Wk.assign(bin=pd.cut(Wk.K, [9, 25, 50, 100, 200, 400, 100000])).groupby("bin", observed=True).agg(n=("H", "size"), H=("H", "sum"), K=("K", "sum"))
    print("clash: windows", len(W), "used", len(Wk), "cells", len(cells), "median yield", round(y_ref, 3), round(time.time() - t_start, 1), "s")

    # ---------------- 2. dark ships
    c2 = cell2(LAT, LON)
    k_all = day * 100000 + c2
    kk, inv = np.unique(k_all, return_inverse=True)
    pair = np.unique(inv.astype(np.int64) * NS + ship_of)
    ntr = np.bincount(pair // NS, minlength=len(kk))         # distinct tracks per (day, 2-degree cell)

    def heard_others(dday, la, lo, own):
        ci = int(cell2(la, lo)); r, c = divmod(ci, 180)
        tot = 0
        for dr in (-1, 0, 1):
            rr = r + dr
            if 0 <= rr < 90:
                for dc in (-1, 0, 1):
                    k = dday * 100000 + rr * 180 + (c + dc) % 180
                    p = np.searchsorted(kk, k)
                    if p < len(kk) and kk[p] == k:
                        tot += ntr[p]
        return tot

    cand = []
    for i in range(NS):
        s = ships[i]; mm = int(s[0])
        if s[3] or mm in DEFAULT_MMSI or not (100000000 <= mm <= 799999999):
            continue
        a, b = START[i], START[i + 1]
        if b - a < 8:
            continue
        ti = T[a:b]; dt = np.diff(ti)
        for j in np.nonzero((dt >= DARK_MIN_DAYS * 86400) & (dt <= DARK_MAX_DAYS * 86400))[0]:
            j0, j1 = a + j, a + j + 1
            km = float(gc_km(LAT[j0], LON[j0], LAT[j1], LON[j1]))
            if km < DARK_MIN_KM:
                continue
            kn = km / 1.852 / (dt[j] / 3600)
            if kn > DARK_MAX_KN:
                continue
            nb = int(np.sum((ti >= T[j0] - 2 * 86400) & (ti <= T[j0])))
            na = int(np.sum((ti >= T[j1]) & (ti <= T[j1] + 2 * 86400)))
            if nb < 3 or na < 3:
                continue
            days = list(range(int(day[j0]) + 1, int(day[j1])))
            if not days:
                continue
            cov = 0
            for dday in days:
                f = ((dday + 0.5) * 86400 - (T[j0] + T0)) / (T[j1] - T[j0])
                la, lo = gc_point(LAT[j0], LON[j0], LAT[j1], LON[j1], min(1.0, max(0.0, f)))
                if heard_others(dday, la, lo, i) >= 3:
                    cov += 1
            cover = cov / len(days)
            if cover >= DARK_MIN_COVER:
                cand.append(dict(i=i, j0=int(j0), j1=int(j1), gap_h=round(dt[j] / 3600, 1), km=round(km), kn=round(kn, 1), cover=round(cover, 2)))
    cand.sort(key=lambda c: -c["gap_h"])
    n_dark_ships = len({c["i"] for c in cand})
    seen, dark = set(), []
    for c in cand:
        if c["i"] in seen:
            continue
        seen.add(c["i"]); s = ships[c["i"]]
        a_, b_ = (float(LAT[c["j0"]]), float(LON[c["j0"]])), (float(LAT[c["j1"]]), float(LON[c["j1"]]))
        dark.append(dict(i=c["i"], name=s[1] or "", mmsi=int(s[0]), cat=s[2], t0=int(T[c["j0"]]), t1=int(T[c["j1"]]),
                         a=[round(a_[0], 3), round(a_[1], 3)], b=[round(b_[0], 3), round(b_[1], 3)],
                         a_area=name(*a_), b_area=name(*b_), gap_h=c["gap_h"], km=c["km"], kn=c["kn"], cover=c["cover"],
                         src=[int(SRC[c["j0"]]), int(SRC[c["j1"]])]))
        if len(dark) >= DARK_LIST:
            break
    gap_days = np.array([c["gap_h"] / 24 for c in cand])
    print("dark: gaps", len(cand), "ships", n_dark_ships, round(time.time() - t_start, 1), "s")

    # ---------------- 3. busiest sea lanes: distinct tracks per 1-degree cell, all sources
    c1 = np.floor(LAT + 90).astype(np.int64) * 360 + np.floor(LON + 180).astype(np.int64) % 360
    cnt = np.bincount(np.unique(c1 * NS + ship_of) // NS, minlength=180 * 360)
    d0 = int(day.min())
    cd = np.unique((c1 * 1000 + (day - d0)) * NS + ship_of) // NS
    cdu, cdn = np.unique(cd, return_counts=True)
    best_day = {}
    for cc, nn in zip(cdu, cdn):
        cell, dx = divmod(int(cc), 1000)
        if nn > best_day.get(cell, (0, 0))[0]:
            best_day[cell] = (int(nn), dx + d0)
    nz = np.nonzero(cnt >= DENS_MIN_SHIPS)[0]
    big = cnt.max() >= 65535
    dens = dict(cell=b64(nz.astype(np.uint32)), n=b64(cnt[nz].astype(np.uint32 if big else np.uint16)), dtype="u32" if big else "u16",
                count=int(len(nz)), max=int(cnt.max()), min=DENS_MIN_SHIPS)
    # lanes, densified to <= ~0.1 degree for point distances
    lanes = json.load(open(os.path.join(out, "shipping_lanes", "src", "Shipping_Lanes_v1.geojson"), encoding="utf-8"))
    LP = {}
    for f in lanes["features"]:
        pts = []
        for ln in f["geometry"]["coordinates"]:
            q = np.asarray(ln, float)
            for p0, p1 in zip(q[:-1], q[1:]):
                n = max(1, int(np.ceil(np.hypot(*(p1 - p0)) / 0.1)))
                pts.append(p0 + (p1 - p0) * np.linspace(0, 1, n, endpoint=False)[:, None])
            pts.append(q[-1:])
        q = np.concatenate(pts); LP[f["properties"]["Type"]] = xyz(q[:, 1], q[:, 0])

    def lane_near(la, lo):
        s = xyz(la, lo); res = {}
        for t, Q in LP.items():
            res[t] = float(R * np.arccos(np.clip((Q @ s).max(), -1, 1)))
        for t in ("Major", "Middle", "Minor"):
            if res[t] <= 100:
                return t, round(res[t])
        t = min(res, key=res.get); return t, round(res[t])

    hot = []
    for cell in nz[np.argsort(-cnt[nz])]:
        la = cell // 360 - 90 + 0.5; lo = cell % 360 - 180 + 0.5
        if any(abs(la - h["lat"]) < HOT_SEP and min(abs(lo - h["lon"]), 360 - abs(lo - h["lon"])) < HOT_SEP / max(0.3, math.cos(math.radians(la))) for h in hot):
            continue
        bd = best_day.get(int(cell), (0, d0)); ln = lane_near(la, lo)
        hot.append(dict(lat=la, lon=lo, ships=int(cnt[cell]), name=name(la, lo), lane=ln[0], lane_km=ln[1], day_ships=bd[0],
                        day=time.strftime("%Y-%m-%d", time.gmtime(bd[1] * 86400)), t=int(bd[1] * 86400 + 43200 - T0)))
        if len(hot) >= HOT_N:
            break
    n_on = sum(1 for h in hot if h["lane_km"] <= 100)

    res = dict(
        clash=dict(cell=CELL, foot_km=FOOT_KM, y_ref=round(y_ref, 3), windows=int(len(Wk)), cells=cells, worst=worst,
                   by_known=[dict(lo=int(iv.left) + 1, hi=int(iv.right), n=int(r.n), y=round(float(r.H / r.K), 3)) for iv, r in yb.iterrows()]),
        dark=dict(items=dark, n_gaps=len(cand), n_ships=n_dark_ships, median_days=round(float(np.median(gap_days)), 1) if len(cand) else None,
                  rule=dict(min_days=DARK_MIN_DAYS, max_days=DARK_MAX_DAYS, min_km=DARK_MIN_KM, max_kn=DARK_MAX_KN, min_cover=DARK_MIN_COVER)),
        lanes=dict(hot=hot, dens=dens, on_lane=n_on),
    )
    p = os.path.join(out, "viewer", "data", "insights.js")
    with open(p, "w", encoding="utf-8") as f:
        f.write("window.INSIGHTS=" + json.dumps(res, separators=(",", ":")) + ";\n")
    os.makedirs(os.path.join(out, "insights"), exist_ok=True)
    summ = json.loads(json.dumps(res)); summ["lanes"].pop("dens"); summ["clash"].pop("cells")
    summ["clash"]["n_cells"] = len(cells); summ["lanes"]["dens_cells"] = dens["count"]; summ["lanes"]["dens_max"] = dens["max"]
    json.dump(summ, open(os.path.join(out, "insights", "insights_summary.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    W.to_csv(os.path.join(out, "insights", "pass_yield_windows.csv.gz"), index=False)
    print(p, os.path.getsize(p), "dark", len(dark), "clash cells", len(cells), "worst", len(worst), "hot", len(hot), round(time.time() - t_start, 1), "s")


if __name__ == "__main__":
    main(sys.argv[1])
