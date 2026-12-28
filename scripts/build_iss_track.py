"""
Build the ISS ground track for the AIS viewer.

Input : a folder of SatChecker JSON responses (historical Space-Track TLEs for NORAD 25544),
        fetched from https://satchecker.cps.iau.org/tools/get-tle-data/?id=25544&id_type=catalog&...
Output: <OUT>/viewer/data/iss_track.js   (60-s samples of ISS sub-satellite lat/lon/alt, packed)
        <OUT>/iss_tle_used.txt            (the element sets used, for provenance)
        <OUT>/iss_check.json              (TLE hand-over accuracy + AIS-vs-ISS footprint check)
Method: SGP4 (sgp4 package); each instant uses the TLE whose epoch is nearest; TEME -> Earth-fixed
        by GMST rotation; WGS-84 geodetic latitude/altitude.
Usage : python build_iss_track.py "<TLE json folder>" "<OUT folder>"
"""
import sys, os, glob, json, base64
import numpy as np, pandas as pd
from sgp4.api import Satrec, jday


def gstime(jd):
    """GMST (IAU-82, same formula as sgp4.propagation.gstime), vectorised, radians"""
    t = (np.asarray(jd) - 2451545.0) / 36525.0
    sec = -6.2e-6 * t**3 + 0.093104 * t**2 + (876600.0 * 3600 + 8640184.812866) * t + 67310.54841
    return np.mod(np.radians(sec / 240.0), 2 * np.pi)

A, F = 6378.137, 1 / 298.257223563
E2 = F * (2 - F)


def load_tles(folder):
    tl = {}
    for f in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            doc = json.load(fh)
        for r in doc.get("data", []):
            l1 = r["tle_line1"].rstrip("\\").rstrip()
            l2 = r["tle_line2"].rstrip("\\").rstrip()
            if l1.startswith("1 25544") and l2.startswith("2 25544"):
                tl[l1[18:32]] = (l1, l2)
    sats = []
    for k in sorted(tl):
        s = Satrec.twoline2rv(*tl[k])
        sats.append((s.jdsatepoch + s.jdsatepochF, s, tl[k]))
    return sats


def teme_to_geodetic(r, jd):
    th = gstime(jd)
    x = r[:, 0] * np.cos(th) + r[:, 1] * np.sin(th)
    y = -r[:, 0] * np.sin(th) + r[:, 1] * np.cos(th)
    z = r[:, 2]
    lon = np.degrees(np.arctan2(y, x))
    p = np.hypot(x, y)
    lat = np.arctan2(z, p * (1 - E2))
    for _ in range(5):
        N = A / np.sqrt(1 - E2 * np.sin(lat) ** 2)
        h = p / np.cos(lat) - N
        lat = np.arctan2(z, p * (1 - E2 * N / (N + h)))
    N = A / np.sqrt(1 - E2 * np.sin(lat) ** 2)
    h = p / np.cos(lat) - N
    return np.degrees(lat), lon, h


def propagate(sats, unix):
    jd = unix / 86400.0 + 2440587.5
    ep = np.array([s[0] for s in sats])
    idx = np.abs(jd[:, None] - ep[None, :]).argmin(axis=1) if len(jd) < 20000 else \
        np.clip(np.searchsorted((ep[1:] + ep[:-1]) / 2, jd), 0, len(ep) - 1)
    r = np.full((len(jd), 3), np.nan)
    for k in np.unique(idx):
        m = idx == k
        jw = np.floor(jd[m] - 0.5) + 0.5
        e, rr, _ = sats[k][1].sgp4_array(jw, jd[m] - jw)
        rr[e != 0] = np.nan
        r[m] = rr
    lat, lon, h = teme_to_geodetic(r, jd)
    return lat, lon, h, idx


def b64(a):
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def gc_deg(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(np.radians, (la1, lo1, la2, lo2))
    return np.degrees(2 * np.arcsin(np.sqrt(np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2)))


def main(tle_dir, out_root):
    sats = load_tles(tle_dir)
    ep = np.array([s[0] for s in sats])
    print(f"{len(sats)} ISS element sets, epochs {pd.to_datetime((ep[0]-2440587.5)*86400, unit='s')} .. "
          f"{pd.to_datetime((ep[-1]-2440587.5)*86400, unit='s')}, max gap {np.diff(ep).max()*24:.1f} h")
    with open(os.path.join(out_root, "iss_tle_used.txt"), "w") as f:
        f.write("# ISS (NORAD 25544) TLEs, source: Space-Track via IAU CPS SatChecker\n")
        for _, _, (l1, l2) in sats:
            f.write(l1 + "\n" + l2 + "\n")

    # time span = viewer data span (with a margin)
    js = open(os.path.join(out_root, "viewer", "data", "ais_data.js"), encoding="utf-8").read()
    head = json.loads(js[js.index("{"):js.rindex("}") + 1].split(',"categories"')[0] + "}")
    t0 = int(head["t0"]) - 6 * 3600
    t1 = t0 + 250 * 86400
    step = 60
    unix = np.arange(t0, t1, step, dtype=float)
    lat, lon, h, _ = propagate(sats, unix)
    ok = np.isfinite(lat)
    print(f"samples {len(unix)}, valid {ok.mean():.4f}, altitude {np.nanmin(h):.0f}-{np.nanmax(h):.0f} km")

    # accuracy: at each hand-over midpoint, compare positions from the two neighbouring TLEs
    mids = (ep[1:] + ep[:-1]) / 2
    diffs = []
    for k in range(len(mids)):
        jw = np.floor(mids[k] - 0.5) + 0.5
        _, ra, _ = sats[k][1].sgp4(jw, mids[k] - jw)
        _, rb, _ = sats[k + 1][1].sgp4(jw, mids[k] - jw)
        diffs.append(np.linalg.norm(np.subtract(ra, rb)))
    diffs = np.array(diffs)

    # AIS cross-check: distance from ISS sub-point to each received ship at receive time
    P = pd.read_csv(os.path.join(out_root, "positions_clean.csv.gz"), usecols=["utc", "lat", "lon"], parse_dates=["utc"])
    tu = (P.utc - pd.Timestamp(0)).dt.total_seconds().values
    ila, ilo, ih, _ = propagate(sats, tu)
    d = gc_deg(P.lat.values, P.lon.values, ila, ilo) * 111.195
    horizon = np.degrees(np.arccos(6371.0 / (6371.0 + ih))) * 111.195
    check = {
        "tle_count": len(sats), "tle_max_gap_hours": round(float(np.diff(ep).max() * 24), 1),
        "tle_handover_discrepancy_km": {"median": round(float(np.median(diffs)), 2),
                                        "p95": round(float(np.percentile(diffs, 95)), 2),
                                        "max": round(float(diffs.max()), 1)},
        "ais_reports_checked": int(len(d)),
        "ship_to_iss_subpoint_km": {q: round(float(np.nanpercentile(d, p)), 0) for q, p in
                                    [("p50", 50), ("p90", 90), ("p99", 99), ("p99.9", 99.9)]},
        "radio_horizon_km_median": round(float(np.nanmedian(horizon)), 0),
        "fraction_within_radio_horizon": round(float(np.nanmean(d <= horizon)), 5),
        "fraction_within_horizon_plus_500km": round(float(np.nanmean(d <= horizon + 500)), 5),
    }
    with open(os.path.join(out_root, "iss_check.json"), "w") as f:
        json.dump(check, f, indent=2)
    print(json.dumps(check, indent=2))

    obj = {"t0_unix": t0, "step": step, "n": int(len(unix)),
           "lat": b64(np.nan_to_num(lat, nan=999).astype(np.float32)),
           "lon": b64(np.nan_to_num(lon, nan=999).astype(np.float32)),
           "alt": b64(np.nan_to_num(h, nan=0).astype(np.float32)),
           "source": f"SGP4 from {len(sats)} Space-Track TLEs (via IAU CPS SatChecker)"}
    with open(os.path.join(out_root, "viewer", "data", "iss_track.js"), "w") as f:
        f.write("window.ISS_DATA=" + json.dumps(obj, separators=(",", ":")) + ";\n")
    print("iss_track.js", round(os.path.getsize(os.path.join(out_root, "viewer", "data", "iss_track.js")) / 1e6, 1), "MB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
