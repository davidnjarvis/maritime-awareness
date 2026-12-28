"""Cut the ship data into the small files the viewer loads as it needs them.

usage: python build_time_slices.py <source folder> <repo> [stamp] [routes.bin]
<source folder> holds the older whole-period layout: data/manifest.json with data/ships_NN.bin.gz, ships_NN.json,
sea_routes.bin.gz and iss.bin.gz (in this repository's history up to commit c42d54a). With <source folder> = <repo> and the
new layout in place, the files are rebuilt from the per-ship files instead. routes.bin (from sea_routes "solve") replaces the predicted routes. Nothing is rounded or dropped.

Writes, under <repo>/data (format: see viewer_data.py):
  tracks.bin.gz   fixes per ship track and vessel category; loaded first
  s/NN.bin.gz     time slices: every fix in that stretch of time, each ship's next fix after it, predicted routes, ISS track
  k/NN.bin.gz     snapshot at the start of every KEY-th slice: each ship's last fix before it (and next one after the slice),
                  so that a jump along the timeline does not need all the slices before
  t/NNN.bin.gz    whole tracks, about 5,000 fixes a file; loaded when a ship is picked
  names.bin.gz    MMSI, name, call sign, IMO, first and last day; loaded when a ship is pointed at or searched for
and updates data/manifest.json. The run ends with a check that reading the files back gives the same numbers.
"""
import gzip, json, os, sys, time
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from viewer_data import Bag, load, pack, path

SLICES, KEY, SHARD = 64, 4, 5000


def read_routes(D, r):
    """the flat route file of scripts/sea_routes (export.py describes it)"""
    n, m, g = (int(v) for v in np.frombuffer(r, "<u4", 3)); o = 12; N = len(D["t"])
    seg = np.frombuffer(r, "<u4", n, o); o += 4 * n; off = np.frombuffer(r, "<u4", n + 1, o); o += 4 * (n + 1)
    la = np.frombuffer(r, "<i4", m, o); o += 4 * m; lo = np.frombuffer(r, "<i4", m, o); o += 4 * m; gap = np.frombuffer(r, "<u4", g, o)
    D["kind"] = np.ones(N, np.int64); D["kind"][gap] = 2; D["kind"][seg] = 3
    W = np.c_[la, lo].astype(np.int64); D["routes"] = {int(j): W[a:b] for j, a, b in zip(seg, off[:-1], off[1:])}


def read_old(src, M):
    N, NT = M["n"], M["ntracks"]; D = Bag(t0=M["t0"], manifest=M, ships=[], routes={})
    for k in ("t", "lat", "lon", "sog", "cog", "src", "vr"):
        D[k] = np.zeros(N, np.int64)
    st = np.zeros(NT + 1, np.int64)
    for c in M["chunks"]:
        b = gzip.open(path(src, c["bin"])).read(); nt, n, f = c["ntracks"], c["nfix"], c["fix0"]
        ls = np.frombuffer(b, "<u4", nt + 1).astype(np.int64); o = 4 * (nt + 1)
        for k, d in (("t", "<u4"), ("lat", "<i4"), ("lon", "<i4")):
            s = np.r_[0, np.cumsum(np.frombuffer(b, d, n, o).astype(np.int64))]; o += 4 * n
            D[k][f:f + n] = s[1:] - np.repeat(s[ls[:-1]], np.diff(ls))
        for k, d, w in (("sog", "<u2", 2), ("cog", "<u2", 2), ("src", "u1", 1), ("vr", "u1", 1)):
            D[k][f:f + n] = np.frombuffer(b, d, n, o); o += w * n
        st[c["track0"]:c["track0"] + nt + 1] = ls + f
        D["ships"] += json.load(open(path(src, c["meta"]), encoding="utf-8"))
    D["start"] = st
    read_routes(D, gzip.open(path(src, M["sea_routes"]["file"])).read())
    I = M["iss"]; b = gzip.open(path(src, I["file"])).read(); n = I["n"]
    D["iss"] = Bag(lat=np.frombuffer(b, "<i2", n).astype(np.int64), lon=np.frombuffer(b, "<i2", n, 2 * n).astype(np.int64), alt=np.frombuffer(b, "<u2", n, 4 * n).astype(np.int64),
                   t0_unix=I["t0_unix"], step=I["step"], n=n)
    return D


def main(src, repo, stamp, routes=None):
    M = json.load(open(os.path.join(src, "data", "manifest.json"), encoding="utf-8")); D = read_old(src, M) if "chunks" in M else load(src)
    if routes: read_routes(D, open(routes, "rb").read())
    st, t = D["start"], D["t"]; N, NT = len(t), len(st) - 1; out = os.path.join(repo, "data"); tr = np.repeat(np.arange(NT), np.diff(st))
    lastfix = np.zeros(N, bool); lastfix[st[1:] - 1] = True
    for d in ("s", "k", "t"):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    size = {}; pool = ThreadPoolExecutor(6); jobs = []

    def put(name, *a):
        def job():
            b = pack(*a); open(os.path.join(out, *name.split("/")), "wb").write(b); return len(b)
        jobs.append((name.split("/")[0], pool.submit(job)))

    def routes(j, D=D):
        r = [np.asarray(D["routes"][int(x)]).reshape(-1, 2) for x in j[D["kind"][j] == 3]]
        dl = [np.diff(np.r_[[[D["lat"][x], D["lon"][x]]], w], axis=0) for x, w in zip(j[D["kind"][j] == 3], r)]
        w = np.concatenate(dl) if dl else np.zeros((0, 2), np.int64)
        return dict(wn=[len(x) for x in r], wlat=w[:, 0], wlon=w[:, 1])

    def fixes(j, first, tbase, p=""):
        d = lambda a: np.where(first, a[j], a[j] - np.r_[0, a[j][:-1]])
        return {p + "t": np.where(first, t[j] - tbase, d(t)), p + "lat": d(D["lat"]), p + "lon": d(D["lon"]), **{p + k: D[k][j] for k in ("sog", "cog", "src", "vr")}}

    def nexts(p):   # the fixes p+1, coded against the fixes p
        n = p + 1; return dict(nt=t[n] - t[p], nlat=D["lat"][n] - D["lat"][p], nlon=D["lon"][n] - D["lon"][p])

    cat = np.array([s[2] for s in D["ships"]]); put("tracks.bin.gz", dict(n=np.diff(st), cat=cat))
    # slices: about the same number of fixes each (the first one smaller: it is what a first visit waits for), cut on whole hours
    q = np.quantile(t, np.r_[.25, np.arange(1, SLICES)] / SLICES); cut = np.unique((q // 3600 * 3600).astype(np.int64)); edge = np.r_[0, cut, int(t.max()) + 1]; K = len(edge) - 1
    sl = np.searchsorted(cut, t, side="right"); I = D["iss"]
    for k in range(K):
        j = np.flatnonzero(sl == k); first = np.r_[True, np.diff(tr[j]) != 0]; fi = np.flatnonzero(first); ln = np.diff(np.r_[fi, len(j)]); ids = tr[j][fi]
        p = j[fi + ln - 1]; p = p[~lastfix[p]]                   # runs that are not the end of their track: also the next fix
        a = max(0, (D.t0 + int(edge[k]) - I.t0_unix) // I.step - 60); b = min(I.n, (D.t0 + int(edge[k + 1]) - I.t0_unix) // I.step + 61)
        a = 0 if k == 0 else a; b = I.n if k == K - 1 else b
        dd = lambda v, a=a, b=b: np.diff(np.diff(v[a:b], prepend=0), prepend=0)
        put(f"s/{k:02d}.bin.gz", dict(id=np.diff(ids, prepend=0), at=j[fi] - st[ids], len=ln, **fixes(j, first, edge[k]), kind=D["kind"][j], **routes(j), **nexts(p),
                                       iss0=[a], ilat=dd(I.lat), ilon=dd(I.lon), ialt=dd(I.alt)))
        if k and k % KEY == 0:
            cnt = np.bincount(tr[t < edge[k]], minlength=NT); ids = np.flatnonzero(cnt); p = st[ids] + cnt[ids] - 1
            far = ~lastfix[p] & (t[np.minimum(p + 1, N - 1)] >= edge[k + 1])
            put(f"k/{k:02d}.bin.gz", dict(id=np.diff(ids, prepend=0), cnt=cnt[ids], t=edge[k] - t[p], lat=D["lat"][p], lon=D["lon"][p], **{c: D[c][p] for c in ("sog", "cog", "src", "vr", "kind")},
                                           **routes(p), far=far, **nexts(p[far])))
    sh = [0]
    while sh[-1] < NT:
        sh.append(max(sh[-1] + 1, int(np.searchsorted(st, st[sh[-1]] + SHARD, side="right")) - 1) if st[sh[-1]] + SHARD < N else NT)
    for k, (a, b) in enumerate(zip(sh, sh[1:])):
        j = np.arange(st[a], st[b]); first = np.zeros(len(j), bool); first[st[a:b] - st[a]] = True
        put(f"t/{k:03d}.bin.gz", dict(**fixes(j, first, 0), kind=D["kind"][j], **routes(j)))
    S = D["ships"]; assert not any("\n" in str(x) for s in S for x in s)
    put("names.bin.gz", dict(mmsi=[int(s[0]) for s in S], d0=t[st[:-1]] // 86400, d1=t[st[1:] - 1] // 86400), "\n".join(str(s[c] or "") for c in (1, 3, 4, 5) for s in S))
    new = {k: v for k, v in M.items() if k not in ("chunks", "sea_routes", "iss", "slices", "shards", "tracks", "names", "stamp")}
    v = "?v=" + stamp; R = M["sea_routes"]
    new |= dict(stamp=stamp, tracks="data/tracks.bin.gz" + v, names="data/names.bin.gz" + v, slices=dict(dir="data/s", t=[int(x) for x in edge], key=KEY, keys="data/k"),
                shards=dict(dir="data/t", track0=sh), sea_routes={k: R[k] for k in ("n", "waypoints", "gaps")}, iss={k: M["iss"][k] for k in ("t0_unix", "step", "n", "source")})
    json.dump(new, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
    for g, f in jobs:
        size.setdefault(g, []).append(f.result())
    for g, s in size.items():
        print(f"{g:14s} {len(s):4d} files, {sum(s) / 1e6:6.2f} MB, largest {max(s) / 1e3:.0f} kB, first {s[0] / 1e3:.0f} kB")
    B = load(repo)
    for c in ("start", "t", "lat", "lon", "sog", "cog", "src", "vr", "kind"):
        assert np.array_equal(D[c], B[c]), c
    for c in ("lat", "lon", "alt"):
        assert np.array_equal(D["iss"][c], B["iss"][c]), "iss " + c
    assert D["routes"].keys() == B["routes"].keys() and all(np.array_equal(w, B["routes"][j]) for j, w in D["routes"].items())
    assert [[str(x or "") for x in s] for s in S] == [[str(x or "") for x in s] for s in B["ships"]]
    print("read back: identical")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else time.strftime("%Y%m%d%H%M", time.gmtime()), sys.argv[4] if len(sys.argv) > 4 else None)
