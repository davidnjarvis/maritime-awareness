"""The viewer's ship data as numpy arrays, read from this repository (needs only numpy).

    from viewer_data import load
    D = load("<repo>")      -> D.t0, D.start, D.t, D.lat, D.lon (1/100000 degree), D.sog, D.cog, D.src, D.vr, D.ships,
                               D.kind (per hop), D.routes {hop: [n, 2] waypoints}, D.iss {lat, lon, alt, t0_unix, step}
Ship i owns the fixes start[i] .. start[i+1]-1, in time order; t is in seconds after t0. ships[i] = [mmsi, name, category,
split-track label, call sign, IMO]. Hop j is the stretch from fix j to fix j+1.

    python viewer_data.py <repo> --ais-data <OUT folder>
writes <OUT>/viewer/data/ais_data.js and iss_track.js, the two input files build_insights.py expects.

File format of data/s/*.bin.gz, data/k/*.bin.gz, data/t/*.bin.gz and data/names.bin.gz (gzip of):
  u32 n, n bytes of JSON {column: [offset, count, width]}, then the columns. A column holds `count` whole numbers, zigzag
  coded (0, -1, 1, -2, ... -> 0, 1, 2, 3, ...), as `width` runs of `count` bytes: all lowest bytes first, then the next.
"""
import base64, gzip, json, os, struct, sys
import numpy as np


class Bag(dict):
    __getattr__ = dict.__getitem__


def pack(cols, text=None):
    head, body, o = {}, [], 0
    for name, v in cols.items():
        v = np.asarray(v, np.int64); z = np.where(v < 0, -2 * v - 1, 2 * v).astype(np.uint64)
        w = max(1, (int(z.max()).bit_length() + 7) // 8) if len(z) else 1
        assert w <= 4, (name, w)
        b = b"".join(((z >> np.uint64(8 * k)) & np.uint64(255)).astype(np.uint8).tobytes() for k in range(w))
        head[name] = [o, len(v), w]; body.append(b); o += len(b)
    if text is not None:
        b = text.encode("utf-8"); head["text"] = [o, len(b), 0]; body.append(b)
    h = json.dumps(head, separators=(",", ":")).encode()
    return gzip.compress(struct.pack("<I", len(h)) + h + b"".join(body), 9, mtime=0)


def unpack(path):
    b = gzip.open(path).read(); n = struct.unpack_from("<I", b)[0]; head = json.loads(b[4:4 + n]); base = 4 + n; out = Bag()
    for name, (o, c, w) in head.items():
        if w == 0:
            out[name] = b[base + o:base + o + c].decode("utf-8"); continue
        z = np.zeros(c, np.uint64)
        for k in range(w):
            z |= np.frombuffer(b, np.uint8, c, base + o + k * c).astype(np.uint64) << np.uint64(8 * k)
        z = z.astype(np.int64); out[name] = np.where(z & 1, -((z + 1) >> 1), z >> 1)
    return out


def undelta(v, first):
    """running sums that start again wherever `first` is true"""
    s = np.cumsum(v); i = np.flatnonzero(first); base = np.zeros(len(v), np.int64)
    if len(i):
        base = np.repeat(s[i] - v[i], np.diff(np.r_[i, len(v)]))
    return s - base


def path(repo, f):
    return os.path.join(repo, *f.split("?")[0].split("/"))


def load(repo):
    M = json.load(open(os.path.join(repo, "data", "manifest.json"), encoding="utf-8")); D = Bag(t0=M["t0"], manifest=M)
    tr = unpack(path(repo, M["tracks"])); D.start = D["start"] = np.r_[0, np.cumsum(tr.n)]
    parts = [unpack(path(repo, f"{M['shards']['dir']}/{k:03d}.bin.gz")) for k in range(len(M["shards"]["track0"]) - 1)]
    first = np.zeros(M["n"], bool); first[D["start"][:-1]] = True
    col = lambda c: np.concatenate([p[c] for p in parts])
    for c in ("t", "lat", "lon"):
        D[c] = undelta(col(c), first)
    for c in ("sog", "cog", "src", "vr", "kind"):
        D[c] = col(c)
    j = np.flatnonzero(D["kind"] == 3); wn = col("wn"); wl, wo = col("wlat"), col("wlon"); e = np.cumsum(wn); f = np.zeros(len(wl), bool); f[e[wn > 0] - wn[wn > 0]] = True
    wl, wo = undelta(wl, f), undelta(wo, f); r = np.repeat(j, wn); W = np.c_[wl + D["lat"][r], wo + D["lon"][r]]
    D["routes"] = {int(a): W[b - n:b] for a, b, n in zip(j, e, wn)}
    nm = unpack(path(repo, M["names"])); tx = nm.text.split("\n"); n = M["ntracks"]
    D["ships"] = [[int(m), a, int(c), s, cs, i] for m, a, c, s, cs, i in zip(nm.mmsi, tx[:n], tr.cat, tx[n:2 * n], tx[2 * n:3 * n], tx[3 * n:])]
    I = M["iss"]; iss = {c: np.zeros(I["n"], np.int64) for c in ("lat", "lon", "alt")}
    for k in range(len(M["slices"]["t"]) - 1):
        s = unpack(path(repo, f"{M['slices']['dir']}/{k:02d}.bin.gz")); a = int(s.iss0[0])
        for c in iss:
            iss[c][a:a + len(s["i" + c])] = np.cumsum(np.cumsum(s["i" + c]))
    D["iss"] = Bag(iss, t0_unix=I["t0_unix"], step=I["step"], n=I["n"]); return D


def write_ais_data(repo, out):
    D = load(repo); d = os.path.join(out, "viewer", "data"); os.makedirs(d, exist_ok=True)
    b = lambda a, t: base64.b64encode(np.asarray(a).astype(t).tobytes()).decode()
    ais = dict(t0=D.t0, start=b(D["start"], "<u4"), t=b(D["t"], "<u4"), lat=b(D["lat"] * 1e-5, "<f4"), lon=b(D["lon"] * 1e-5, "<f4"),
               src=b(D["src"], "u1"), ships=D["ships"], categories=D["manifest"]["categories"])
    I = D["iss"]; bad = I.lat == 32767
    iss = dict(t0_unix=I.t0_unix, step=I.step, n=I.n, lat=b(np.where(bad, 999, I.lat / 100), "<f4"), lon=b(I.lon / 100, "<f4"), alt=b(I.alt / 100, "<f4"))
    for f, v, o in (("ais_data.js", "AIS_DATA", ais), ("iss_track.js", "ISS_TRACK", iss)):
        with open(os.path.join(d, f), "w", encoding="utf-8") as fh:
            fh.write(f"window.{v}=" + json.dumps(o, separators=(",", ":"), ensure_ascii=False) + ";\n")
        print(os.path.join(d, f))


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[2] != "--ais-data":
        sys.exit(__doc__)
    write_ais_data(sys.argv[1], sys.argv[3])
