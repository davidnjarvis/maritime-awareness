"""data/d/N.bin.gz: the viewer's traffic density layer, one file per ship type (N: its number in the categories of manifest.json).

    python build_density.py <repo>          (needs only numpy; a few seconds)

Unit: ship-days. A ship counts once in a grid square for every UTC day on which it was heard there. A plain count of positions
would favor ships that stay in view of the ISS for longer. Per type three grids: a = every position, m = moving (1 knot or more),
s = still (under 1 knot). Fishing vessels have four more, by what the ship seems to be doing at each position:
  fa  active fishing: 1.5 to 4.5 knots and turning, i.e. compared with its position before or after (if within 24 h) the course
      differs by 30 degrees or more, or it got less than 70 % as far as that speed would have taken it in a straight line
  fs  not making way: under 1 knot (at anchor, waiting, drifting, in port)
  ft  making way: over 4.5 knots, or slow but holding a straight course
  fu  cannot tell: slow with no other position within 24 h, 1 to 1.5 knots, or no speed sent
A ship-day may be in more than one of these. This is a rule of thumb on speed and course, not a record of fishing.
File (format: see viewer_data.py): <grid>_i cell numbers as differences, _v ship-days; cell = row * (360/STEP) + column,
row 0 at 90 S, column 0 at 180 W; step = STEP in 1/100 degree. Set DENSV in lib/density.js after a new run.
"""
import os, sys
import numpy as np
from viewer_data import load, pack

STEP = .5


def km(la1, lo1, la2, lo2):
    a, b, c, d = (np.radians(v * 1e-5) for v in (la1, lo1, la2, lo2))
    h = np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def fishing(D, ship):   # per position: 0 cannot tell, 1 active, 2 not making way, 3 making way
    v, c, n = D.sog / 10, D.cog / 10, len(D.t); slow = (v >= 1.5) & (v <= 4.5); turn, straight = np.zeros(n, bool), np.zeros(n, bool)
    i = np.flatnonzero((ship[1:] == ship[:-1]) & (np.diff(D.t) <= 86400) & (np.diff(D.t) > 0)); k = i + 1
    hours = (D.t[k] - D.t[i]) / 3600; far = km(D.lat[i], D.lon[i], D.lat[k], D.lon[k]) / 1.852
    dc = np.abs((c[k] - c[i] + 180) % 360 - 180); known = (D.cog[k] < 3600) & (D.cog[i] < 3600)
    for me, other in ((i, k), (k, i)):
        z = (known & (dc >= 30) & (D.sog[other] < 1023) & (v[other] >= 1)) | (far < .7 * v[me] * hours)
        np.logical_or.at(turn, me, z); np.logical_or.at(straight, me, ~z)
    out = np.zeros(n, np.int8); ok = D.sog < 1023
    out[ok & (v < 1)] = 2; out[ok & (v > 4.5)] = 3; out[slow & straight] = 3; out[slow & turn] = 1; return out


def main(repo):
    D = load(repo); ship = np.repeat(np.arange(len(D["start"]) - 1), np.diff(D["start"])); cat = np.array([s[2] for s in D.ships])[ship]
    C = D.manifest["categories"]; nx = round(360 / STEP); ny = round(180 / STEP); day = (D.t + D.t0) // 86400; day -= day.min()
    cell = np.clip((D.lat * 1e-5 + 90) // STEP, 0, ny - 1).astype(np.int64) * nx + np.clip((D.lon * 1e-5 + 180) // STEP, 0, nx - 1).astype(np.int64)
    folder = os.path.join(repo, "data", "d"); os.makedirs(folder, exist_ok=True)

    def grid(out, name, m):
        u = np.unique(cell[m] * 10 ** 9 + ship[m] * 1000 + day[m]) // 10 ** 9   # one per cell, ship and day
        i, v = np.unique(u, return_counts=True); out[name + "_i"], out[name + "_v"] = np.diff(i, prepend=0), v
        print(f"{name:4s} {v.sum():9,} ship-days in {len(i):7,} cells, most {v.max():6,}")
    ok = D.sog < 1023
    f = fishing(D, ship)
    for k, c in enumerate(C):
        m = cat == k; print(c); out = dict(step=[round(STEP * 100)])
        for g, w in (("a", ok | True), ("m", ok & (D.sog >= 10)), ("s", ok & (D.sog < 10))):
            grid(out, g, m & w)
        if c == "Fishing":
            for g, x in (("fa", 1), ("fs", 2), ("ft", 3), ("fu", 0)):
                grid(out, g, m & (f == x)); print("     positions", int((m & (f == x)).sum()))
        b = pack(out); open(os.path.join(folder, f"{k}.bin.gz"), "wb").write(b); print(f"     {len(b) / 1e3:.0f} kB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
