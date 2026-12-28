"""The ISS track of the viewer, from NASA's own records.

usage: python build_iss_track.py <work folder> [repo]
<work folder> gets the downloads (about 200 MB, only fetched when missing) and iss_track.npz, the track in full precision
(track_at() reads it). With [repo], the track is also written into data/s/*.bin.gz and data/manifest.json of the site.
Needs numpy and cdflib; takes about a minute after the downloads.

Inputs, all work of NASA (public domain / CC0; see DATA-LICENSES.md):
  1. ISS position every minute (latitude, longitude, altitude) in the record of the station's radiation monitor TEPC: data set
     ISS_DOSANL_TEPC, Space Radiation Analysis Group, NASA Johnson Space Center (E. Semones), doi:10.48322/0ba1-1764,
     from NASA's Space Physics Data Facility.
  2. ISS state vectors from the trajectory page of NASA Human Space Flight ("Realtime Data"), copies kept by the Internet Archive.

Method
  a. The record's longitudes were made with the Earth rotation angle where sidereal time belongs. The difference (0.21-0.22
     degree, a textbook polynomial) is taken off.
  b. Overlapping 3-hour orbits (gravity terms J2-J4 and typical drag) are fitted to the points and blended.
  c. The record's orbits are tilted by up to 0.04 degree too little, by an amount that changes when the station's stored orbit
     was renewed. Each fitted orbit is turned about its node to the inclination of NASA's state vectors.
  d. After an engine burn the record can run on along the old orbit for some hours and then jump to the right one. The orbit
     after a jump is followed back to where it meets the record, and replaces the record between the two.
  e. In gaps, the orbits from both sides are carried into the gap and blended. In the two gaps longer than a day NASA's state
     vectors are used too, up to the engine burn in the second one.
Grid: one position per minute from 2016-09-12 18:00:08 UTC; latitude and longitude in 1/100 degree, height in 1/100 km.
"""
import datetime as dt, glob, json, os, re, sys, time, urllib.request
import numpy as np
from concurrent.futures import ProcessPoolExecutor

T0, STEP, N = 1473703208, 60, 389160                 # the viewer's time grid
SPDF = "https://spdf.gsfc.nasa.gov/pub/data/international_space_station_iss/dos_tepc/"
CDFS = ["iss_dosanl_tepc_201512300148_v01.cdf", "iss_dosanl_tepc_201612300157_v01.cdf"]
PAGE = "spaceflight.nasa.gov/realdata/sightings/SSapplications/Post/JavaSSOP/orbit/ISS/SVPOST.html"
PAGES = "20160821015641 20160912055728 20160914043645 20160915231237 20160921104809 20161003103125 20161023010700 20161123045047 20170208163228 20170328200335".split()
SOURCE = "NASA: ISS_DOSANL_TEPC (Johnson Space Center, doi:10.48322/0ba1-1764, via SPDF) and Human Space Flight trajectory pages"
MU, RE, OM = 398600.4418, 6378.137, 7.292115e-5; J2, J3, J4 = 1.08262668e-3, -2.53265648e-6, -1.61962159e-6
BAD = (1484241600, 1484265600)                       # 2017-01-12 17:20 to 24:00: positions in the record jump about and fit no orbit
BURNS = (1478057919, 1491230145)                     # 2016-11-02 03:38:39 and 2017-04-03 14:35:45: engine burns next to or in a gap, listed on the NASA pages
E2 = (2 - 1 / 298.257223563) / 298.257223563; DRAG = 4e-12; SPAN = 3 * 3600; norm = lambda v: np.linalg.norm(v, axis=-1)


# ---- frames
def cent(t): return (np.asarray(t) / 86400 + 2440587.5 - 2451545) / 36525
def gmst(t): T = cent(t); return np.radians(((-6.2e-6 * T**3 + .093104 * T**2 + (876600 * 3600 + 8640184.812866) * T + 67310.54841) / 240) % 360)
def spin(v, g): c, s = np.cos(g), np.sin(g); return np.stack([v[..., 0] * c - v[..., 1] * s, v[..., 0] * s + v[..., 1] * c, v[..., 2]], -1)


def to_xyz(la, lo, h):
    a, o = np.radians(la), np.radians(lo); n = RE / np.sqrt(1 - E2 * np.sin(a)**2)
    return np.stack([(n + h) * np.cos(a) * np.cos(o), (n + h) * np.cos(a) * np.sin(o), (n * (1 - E2) + h) * np.sin(a)], -1)


def to_geo(p):
    r = np.hypot(p[:, 0], p[:, 1]); a = np.arctan2(p[:, 2], r * (1 - E2))
    for _ in range(6):
        n = RE / np.sqrt(1 - E2 * np.sin(a)**2); a = np.arctan2(p[:, 2] + E2 * n * np.sin(a), r)
    return np.degrees(a), np.degrees(np.arctan2(p[:, 1], p[:, 0])), r / np.cos(a) - RE / np.sqrt(1 - E2 * np.sin(a)**2)


def precession(t):                                   # J2000 -> mean equator and equinox of date (IAU 1976)
    T = cent(t); z, th, ze = (np.radians((a * T + b * T * T + c * T**3) / 3600) for a, b, c in ((2306.2181, 1.09468, .018203), (2004.3109, -.42665, -.041833), (2306.2181, .30188, .017998)))
    r3 = lambda a: np.array([[np.cos(a), np.sin(a), 0], [-np.sin(a), np.cos(a), 0], [0, 0, 1]])
    return r3(-z) @ np.array([[np.cos(th), 0, -np.sin(th)], [0, 1, 0], [np.sin(th), 0, np.cos(th)]]) @ r3(-ze)


# ---- orbits: states are [6, ...] arrays (km, km/s) in the equator frame of date
def force(y, B):
    x, w, z, vx, vy, vz = y; r = np.sqrt(x * x + w * w + z * z); s = z / r; s2 = s * s; m = MU / r**3; q = RE / r
    a2, a3, a4 = 1.5 * J2 * q * q, 2.5 * J3 * q**3, .625 * J4 * q**4
    f = m * (-1 + a2 * (5 * s2 - 1) + a3 * s * (7 * s2 - 3) + a4 * (-3 + 42 * s2 - 63 * s2 * s2))
    g = m * z * (-1 + a2 * (5 * s2 - 3) + a4 * (15 - 70 * s2 + 63 * s2 * s2)) + m * r * a3 * (7 * s2 * s2 - 6 * s2 + .6)
    ux, uy = vx + OM * w, vy - OM * x; k = -B * np.sqrt(ux * ux + uy * uy + vz * vz)
    return np.stack([vx, vy, vz, x * f + k * ux, w * f + k * uy, g + k * vz])


def fly(y, n, step=60.):
    """the state now and after each of n steps (negative steps go back in time): [n + 1, 6, ...]"""
    out = np.empty((n + 1,) + y.shape); out[0] = y; h = step / 2
    for i in range(n):
        for _ in range(2):
            a = force(y, DRAG); b = force(y + h / 2 * a, DRAG); c = force(y + h / 2 * b, DRAG); d = force(y + h * c, DRAG); y = y + h / 6 * (a + 2 * b + 2 * c + d)
        out[i + 1] = y
    return out


def cubic(X, u):                                     # X sampled at 0, 1, 2 ...; value at u
    k = np.clip(np.floor(u).astype(int), 1, len(X) - 3); f = (u - k).reshape((-1,) + (1,) * (X.ndim - 1))
    return X[k - 1] * (-f * (f - 1) * (f - 2) / 6) + X[k] * ((f + 1) * (f - 1) * (f - 2) / 2) + X[k + 1] * (-(f + 1) * f * (f - 2) / 2) + X[k + 2] * ((f + 1) * f * (f - 1) / 6)


def fit(e, Q, first, last):
    """orbits through the points first[k] .. last[k] - 1; far-off points count little"""
    rng = list(zip(first, last)); n = int(max(e[b - 1] - e[a] for a, b in rng) // 60) + 3; Y = []
    for i in first:
        c = np.polyfit((e[i:i + 9] - e[i]) / 300, Q[i:i + 9], 4); Y.append(np.r_[c[4], c[3] / 300])
    Y = np.stack(Y, 1); dl = np.r_[[.1] * 3, [1e-4] * 3]
    for _ in range(4):
        P = np.repeat(Y[:, :, None], 7, 2)
        for j in range(6): P[j, :, j + 1] += dl[j]
        T = fly(P, n)
        for w, (a, b) in enumerate(rng):
            M = cubic(T[:, :3, w], (e[a:b] - e[a]) / 60); r = Q[a:b] - M[:, :, 0]; J = (M[:, :, 1:] - M[:, :, :1]) / dl; g = (1 / (1 + (norm(r) / 6)**2))[:, None]
            Y[:, w] += np.linalg.lstsq((J * g[:, :, None]).reshape(-1, 6), (r * g).ravel(), rcond=1e-14)[0]
    return Y


def _fit(a): return fit(*a)
def fits(pool, e, Q, first, last): return np.concatenate(list(pool.map(_fit, [(e, Q, first[p], last[p]) for p in np.array_split(np.arange(len(first)), 16) if len(p)])), 1)


def windows(e, cut, step, span=SPAN):
    """first and end samples of stretches of `span` seconds, one every `step` seconds, that do not run across a cut"""
    A, B = [], []
    for a, b in zip(np.r_[0, cut], np.r_[cut, len(e)]):
        for i in np.unique(np.r_[np.searchsorted(e, np.arange(e[a], max(e[b - 1] - span, e[a]) + 1, step)), np.searchsorted(e, e[b - 1] - span)]).clip(a, b - 1):
            j = min(b, np.searchsorted(e, e[i] + span + 1))
            if j - i > 40: A.append(i); B.append(j)
    return np.array(A), np.array(B)


def plane(T):                                        # mean plane of trajectories [n, 6, m]: node direction, inclination
    h = np.cross(T[:, :3], T[:, 3:], axis=1).mean(0); h /= np.sqrt((h**2).sum(0)); n = np.stack([-h[1], h[0], 0 * h[0]])
    return n / np.sqrt((n**2).sum(0)), np.arccos(h[2])


def turn(v, n, a): return v * np.cos(a) + np.cross(n, v, axis=0) * np.sin(a) + n * (n * v).sum(0) * (1 - np.cos(a))


def tilt(y, i0):
    """turn the orbits with states y about their nodes to the inclination i0; also returns the nodes and angles"""
    n, i = plane(fly(y, 185)); return np.concatenate([turn(y[:3], n, i0 - i), turn(y[3:], n, i0 - i)]), n, i0 - i


# ---- inputs
def fetch(url, path):
    for k in range(6):
        if os.path.exists(path): return
        try:
            b = urllib.request.urlopen(url, timeout=600).read(); open(path, "wb").write(b)
        except OSError:
            time.sleep(10 * (k + 1))
    raise SystemExit("could not fetch " + url)


def read_record(work):
    import cdflib
    t, L = [], []
    for f in CDFS:
        fetch(SPDF + f, os.path.join(work, f)); c = cdflib.CDF(os.path.join(work, f))
        t.append(np.asarray(cdflib.cdfepoch.unixtime(c.varget("Epoch")))); L.append(np.stack([c.varget(v).astype(float) for v in NAMES], 1))
    t, i = np.unique(np.concatenate(t).round(), return_index=True); L = np.concatenate(L)[i]
    k = (t > T0 - 6 * 3600) & (t < T0 + STEP * N + 6 * 3600) & (abs(L[:, 0]) < 53) & (L[:, 2] > 350) & (L[:, 2] < 460) & ~((t > BAD[0]) & (t < BAD[1])); t, L = t[k], L[k]; T = cent(t)
    L[:, 1] -= (.014506 + 4612.156534 * T + 1.3915817 * T * T) / 3600                     # step a
    return t, spin(to_xyz(*L.T), gmst(t))


def read_pages(work):
    """state vectors [(time, state)] of the archived trajectory pages"""
    V = {}
    for p in PAGES:
        f = os.path.join(work, p + ".html"); fetch(f"https://web.archive.org/web/{p}id_/http://{PAGE}", f)
        for b in re.sub(r"<[^>]*>", " ", open(f, encoding="latin1").read()).split("Vector Time (GMT):")[1:]:
            y, d, c = b.split()[0].split("/"); h, m, s = c.split(":")
            t = dt.datetime(int(y), 1, 1, tzinfo=dt.timezone.utc).timestamp() + (int(d) - 1) * 86400 + int(h) * 3600 + int(m) * 60 + float(s); q = b[b.index("J2K Cartesian"):]
            v = np.array([float(re.search(c + r"\s*=\s*\S+\s+(?:feet\s+|feet/sec\s+)?" + c + r"\s*=\s*(\S+)", q)[1]) for c in ("X", "Y", "Z", "XDOT", "YDOT", "ZDOT")]) / 1000
            P = precession(t); V[t] = np.r_[P @ v[:3], P @ v[3:]]                         # a later page replaces an earlier one
    return sorted(V.items())


# ---- step d
def clock(t): return t + (np.asarray(t) >= 1483228800)     # seconds that really passed: 2016 ended with a leap second
def utc(t): return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def turned(e, Q, Y, A, i0):                          # step c: orbits, and the points with the orbit nearest in time
    Y, nd, a = tilt(Y, i0); k = np.searchsorted(e[A] + SPAN / 2 + 600, e).clip(0, len(A) - 1); return Y, turn(Q.T, nd[:, k], a[k]).T


def jumps(e, Q, Y, A, B):
    """samples at which the record leaves its own orbit by more than 2.5 km at once"""
    T = fly(Y, SPAN // 60 + 3)[:, :3]; J = np.zeros(len(e)); C = np.zeros(len(e))
    for w, (a, b) in enumerate(zip(A, B)):
        q = norm(np.diff(Q[a:b] - cubic(T[:, :, w], (e[a:b] - e[a]) / 60), axis=0)); J[a + 1:b] += q; C[a + 1:b] += 1
    J /= np.maximum(C, 1); k = np.flatnonzero(J > 2.5); return k[[J[x] == J[max(0, x - 3):x + 4].max() for x in k]] if len(k) else k


def mend(pool, e, Q, i0, log):
    gap = np.unique(np.r_[np.flatnonzero(np.diff(e) > 1800) + 1, np.searchsorted(e, BURNS)]); A, B = windows(e, gap, 1800); Y, Q = turned(e, Q, fits(pool, e, Q, A, B), A, i0)
    cut = jumps(e, Q, Y, A, B); z = np.unique(np.r_[0, gap, cut, len(e)])
    for a, b in zip(z, z[1:]):                       # between two jumps in a short time the record cannot be trusted: leave it out
        if e[b - 1] - e[a] < SPAN and (a in cut or b in cut):
            Q[a:b] = np.nan; log.append(f"{utc(e[a])} to {utc(e[b - 1])}: between jumps, left out")
    ok = ~np.isnan(Q[:, 0]); at = np.cumsum(ok) - ok; cut = np.unique([at[c] for c in cut if ok[c:].any()]); e, Q = e[ok], Q[ok]
    cut = cut[cut > 0]; allcut = np.unique(np.r_[np.flatnonzero(np.diff(e) > 1800) + 1, cut]); A = []; B = []
    for c in cut:                                    # the orbit in the 6 hours after each jump
        z = allcut[allcut > c]; A.append(c); B.append(min(np.searchsorted(e, e[c] + 2 * SPAN), z[0] if len(z) else len(e)))
    A, B = np.array(A), np.array(B); k = (B - A > 40); A, B = A[k], B[k]
    for w in range(len(A))[::-1]:                    # last jump first
        c = A[w]; a0 = np.searchsorted(e, e[c] - 36 * 3600); back = fly(fit(e, Q, A[w:w + 1], B[w:w + 1])[:, 0], 36 * 60 + 5, -60.)[:, :3]
        d = norm(Q[a0:c] - cubic(back, (e[c] - e[a0:c]) / 60)); d = np.array([np.median(d[max(0, x - 5):x + 1]) for x in range(len(d))]) if len(d) else d
        if len(d) < 10 or d[-1] < 5: continue
        near = np.flatnonzero(d < 1.5); lo = near[-1] if len(near) else int(np.argmin(d))            # where the two orbits meet
        log.append(f"{utc(e[a0 + lo])} to {utc(e[c])}: record up to {d[lo:].max():.0f} km off, replaced; the orbits meet within {d[lo]:.1f} km"); Q[a0 + lo:c] = cubic(back, (e[c] - e[a0 + lo:c]) / 60)
    return e, Q


def build(work, pool):
    log = []; e, Q = read_record(work); e = clock(e); z = np.r_[0, np.flatnonzero(np.diff(e) > 1800) + 1, len(e)]; keep = np.repeat(np.diff(z) > 60, np.diff(z)); e, Q = e[keep], Q[keep]  # no crumbs between gaps
    V = [(clock(t), s) for t, s in read_pages(work)]; i0 = np.median(plane(fly(np.stack([s for _, s in V], 1), 185))[1])
    e, Q = mend(pool, e, Q, i0, log); gap = np.unique(np.r_[np.flatnonzero(np.diff(e) > 1800) + 1, np.searchsorted(e, BURNS)]); A, B = windows(e, gap, 1800); Y = tilt(fits(pool, e, Q, A, B), i0)[0]; ep, en = e[A], e[B - 1]
    X = np.zeros((N, 3)); W = np.zeros(N); g = clock(T0 + STEP * np.arange(N)); T = fly(Y, SPAN // 60 + 3)[:, :3]
    for w in range(len(ep)):                                                               # step b: blend, most weight mid-way
        a, b = np.searchsorted(g, [ep[w], en[w] + 1]); u = (g[a:b] - ep[w]) / 60; k = np.minimum(u, (en[w] - ep[w]) / 60 - u).clip(0) + .1; X[a:b] += k[:, None] * cubic(T[:, :, w], u); W[a:b] += k
    X /= np.maximum(W, 1e-9)[:, None]
    hole = np.flatnonzero(W == 0)
    for h in np.split(hole, np.flatnonzero(np.diff(hole) > 1) + 1):                         # step e
        l = np.flatnonzero(en <= g[h[0]])[-1]; r = np.flatnonzero(ep >= g[h[-1]])[0]; a, b = en[l], ep[r]; off = []
        # (vectors after the burn assume its planned size: not used)
        nodes = [(ep[l], Y[:, l])] + [(t, s) for t, s in V if b - a > 86400 and a + 3600 < t < b - 3600 and not a < BURNS[1] <= t] + [(ep[r], Y[:, r])]
        for (ta, ya), (tb, yb) in zip(nodes, nodes[1:]):
            n = int((tb - ta) // 60) + 5; lo, hi = max(ta, a), min(tb, b); m = np.flatnonzero((g > lo) & (g < hi)); F, R = cubic(fly(ya, n)[:, :3], (g[m] - ta) / 60), cubic(fly(yb, n, -60.)[:, :3], (tb - g[m]) / 60)
            u = ((g[m] - lo) / (hi - lo))[:, None]
            burn = [x for x in BURNS if lo < x < hi]
            if burn:                                 # the old orbit up to the burn, the new one after it, joined where they come together
                q = min(np.searchsorted(g[m], burn[0]), len(m) - 1); z = (F - R)[q] / 2; c = u[q]; X[m] = np.where(u < c, F - z * u / c, R + z * (1 - u) / max(1 - c, 1e-9)); off.append(2 * norm(z)); continue
            X[m] = F * (1 - u) + R * u; off.append(norm(F - R).max())
        if b - a > 7200 or max(off) > 3: log.append(f"gap {utc(a)}, {(b - a) / 3600:.1f} h, {len(nodes) - 2} state vectors inside: the orbits from both sides differ by up to {', '.join(f'{x:.0f}' for x in off)} km")
    print(f"{len(e)} points of the record, {len(V)} state vectors, inclination {np.degrees(i0):.4f} degree"); print("\n".join(log)); bad = np.flatnonzero((norm(X) < 6700) | (norm(X) > 6850))
    assert not len(bad), (len(bad), [utc(T0 + STEP * x) for x in bad[:5]])
    return X


def track_at(npz, unix):
    """latitude, longitude, height (km) at any times, from iss_track.npz"""
    Z = np.load(npz); g = Z["t0"] + Z["step"] * np.arange(len(Z["lat"])); X = spin(to_xyz(Z["lat"], Z["lon"], Z["alt"]), gmst(g)); unix = np.asarray(unix, float)
    return to_geo(spin(cubic(X, (unix - g[0]) / Z["step"]), -gmst(unix)))


def write(repo, lat, lon, alt):
    from viewer_data import pack, path, unpack
    M = json.load(open(os.path.join(repo, "data", "manifest.json"), encoding="utf-8")); q = [np.round(v * 100).astype(np.int64) for v in (lat, lon, alt)]
    for f in sorted(glob.glob(os.path.join(repo, "data", "s", "*.bin.gz"))):
        S = unpack(f); a = int(S["iss0"][0]); b = a + len(S["ilat"])
        for c, v in zip(("ilat", "ilon", "ialt"), q): S[c] = np.diff(np.diff(v[a:b], prepend=0), prepend=0)
        open(f, "wb").write(pack(S))
    M["iss"]["source"] = SOURCE; M["stamp"] = time.strftime("%Y%m%d%H%M", time.gmtime())
    json.dump(M, open(os.path.join(repo, "data", "manifest.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
    print(f"written into {repo}/data with stamp {M['stamp']}: put this stamp on data/manifest.json in index.html too, then run build_surveys.py --positions")


NAMES = ("LATITUDE", "LONGITUDE", "ALTITUDE")
if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    os.makedirs(sys.argv[1], exist_ok=True)
    with ProcessPoolExecutor(min(8, os.cpu_count() // 2 or 1)) as pool: X = build(sys.argv[1], pool)
    lat, lon, alt = to_geo(spin(X, -gmst(T0 + STEP * np.arange(N))))
    np.savez_compressed(os.path.join(sys.argv[1], "iss_track.npz"), t0=T0, step=STEP, lat=lat, lon=lon, alt=alt)
    if len(sys.argv) > 2: write(sys.argv[2], lat, lon, alt)
