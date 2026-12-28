"""data/g: every received position, cut up by place, for the viewer's geofence search. A search inside a shape then loads only
the squares the shape touches, not all the ship data.

    python build_fix_tiles.py <repo>          (needs only numpy; about a minute)

The world is halved both ways again and again until a square holds at most CAP positions. data/g/NNN.bin.gz (format: see
viewer_data.py) holds one square, in ship and time order: len = how many positions in a row belong to one ship; then, for the
first position of each such run, j0 (its number in the whole data set, as differences), t0 (minutes after manifest t0), la0, lo0
(1/10000 degree, as differences from the run before); and for the others the differences dj, dt, dla, dlo; sog (0.1 knot, 1023: not
sent) for all. The ship follows from the position's number. data/g/index.bin.gz: per square n, the box its positions fill (1/100
degree) and the file size in kB; and skb, the sizes of the files in data/s, which a search over a short time uses instead when
that is less to load. Run this again after the ship data change (build_time_slices.py), and set FIXV in lib/geofence.js.
"""
import os, sys
import numpy as np
from viewer_data import load, pack, path

CAP = 12000


def main(repo):
    D = load(repo); n = len(D.t); ship = np.repeat(np.arange(len(D["start"]) - 1), np.diff(D["start"]))
    r4 = lambda v: np.floor(v / 10 + .5).astype(np.int64)
    la, lo, t, sog = D.lat, D.lon, D.t // 60, D.sog
    sq, todo = [], [(-9000000, -18000000, 9000000, 18000000, np.arange(n))]
    while todo:
        a, b, c, d, ix = todo.pop()
        if not len(ix):
            continue
        if len(ix) <= CAP or c - a < 2000:
            sq.append(ix); continue
        m, q = (a + c) // 2, (b + d) // 2; N, E = la[ix] >= m, lo[ix] >= q
        for no, ea, box in ((0, 0, (a, b, m, q)), (0, 1, (a, q, m, d)), (1, 0, (m, b, c, q)), (1, 1, (m, q, c, d))):
            todo.append((*box, ix[(N == no) & (E == ea)]))
    out = os.path.join(repo, "data", "g"); os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        if f.endswith(".bin.gz"):
            os.remove(os.path.join(out, f))
    I = dict(n=[], s=[], w=[], e=[], N=[], kb=[]); total = 0
    for k, ix in enumerate(sq):
        s = ship[ix]; first = np.r_[True, s[1:] != s[:-1]]; i = np.flatnonzero(first); A, B = r4(la[ix]), r4(lo[ix])
        d0 = lambda v: np.diff(v, prepend=0); d1 = lambda v: np.diff(v, prepend=0)[~first]
        z = pack(dict(len=np.diff(np.r_[i, len(ix)]), j0=d0(ix[i]), t0=t[ix][i], la0=d0(A[i]), lo0=d0(B[i]), dj=d1(ix), dt=d1(t[ix]), dla=d1(A), dlo=d1(B), sog=sog[ix]))
        open(os.path.join(out, f"{k:03d}.bin.gz"), "wb").write(z); total += len(z)
        for c, v in zip("nswNe", (len(ix), A.min() // 100, B.min() // 100, -(-A.max() // 100), -(-B.max() // 100))):
            I[c].append(int(v))
        I["kb"].append(-(-len(z) // 1000))
    M = D.manifest["slices"]; I["skb"] = [-(-os.path.getsize(path(repo, f"{M['dir']}/{k:02d}.bin.gz")) // 1000) for k in range(len(M["t"]) - 1)]
    open(os.path.join(out, "index.bin.gz"), "wb").write(pack(I))
    print(f"{len(sq)} squares, {sum(I['n']):,} of {n:,} positions, {total / 1e6:.1f} MB, largest {max(I['kb'])} kB, index {os.path.getsize(os.path.join(out, 'index.bin.gz'))} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
