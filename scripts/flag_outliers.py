"""Find ship positions that cannot be right. They were taken out before publishing.
usage: python flag_outliers.py <repo> [outliers.csv]
A fix is an outlier when
  - the ship would have to sail faster than 60 knots both from the fix before it and to the fix after it, or
  - it lies outside the ISS's AIS radio horizon at that moment (plus 500 km for bent signals, late clocks and the 60-s track).
Reads the published tracks, so it finds next to nothing in this repository (none too fast, 9 of 2.5 million outside): it is a check on new
data. Needs numpy.

Written again in December 2026 from the rule in README.md because the first version of this script was lost. The margin of
500 km is an assumption, taken from the check in build_iss_track.py."""
import csv, sys
import numpy as np
from viewer_data import load

MAX_KN, MARGIN_KM, R = 60, 500, 6371.0


def km(la1, lo1, la2, lo2):
    a, b = np.radians(la1), np.radians(la2)
    return 2 * R * np.arcsin(np.sqrt(np.clip(np.sin((b - a) / 2) ** 2 + np.cos(a) * np.cos(b) * np.sin(np.radians(lo2 - lo1) / 2) ** 2, 0, 1)))


def flag(D):
    la, lo, t = D.lat / 1e5, D.lon / 1e5, D.t; own = np.repeat(np.arange(len(D.start) - 1), np.diff(D.start)); same = own[1:] == own[:-1]
    v = km(la[:-1], lo[:-1], la[1:], lo[1:]) / 1.852 / np.maximum(np.diff(t), 1) * 3600; fast = same & (v > MAX_KN); speed = np.zeros(len(t), bool); speed[1:-1] = fast[:-1] & fast[1:]
    I = D.iss; k = np.clip(np.rint((t + D.t0 - I["t0_unix"]) / I["step"]).astype(int), 0, len(I["lat"]) - 1)
    unit = lambda c: I[c][k] / 100      # stored in 1/100 degree and 1/100 km; latitude 32767 = no position for that minute
    far = (I["lat"][k] != 32767) & (km(la, lo, unit("lat"), unit("lon")) > R * np.arccos(R / (R + unit("alt"))) + MARGIN_KM)
    return speed, far, own


if __name__ == "__main__":
    D = load(sys.argv[1]); s, f, own = flag(D); print(f"{len(D.t)} fixes: {s.sum()} too fast on both sides, {f.sum()} outside the ISS's radio horizon + {MARGIN_KM} km")
    for n, q in (("src 0 raw signal", D.src == 0), ("src 1", D.src == 1), ("src 2", D.src == 2)): print("  ", n, q.sum(), "fixes,", (s & q).sum(), "too fast,", (f & q).sum(), "outside")
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", newline="", encoding="utf-8") as h:
            w = csv.writer(h); w.writerow(["mmsi", "unix_time", "lat", "lon", "too_fast", "outside_horizon"])
            for j in np.flatnonzero(s | f): w.writerow([D.ships[own[j]][0], int(D.t[j] + D.t0), D.lat[j] / 1e5, D.lon[j] / 1e5, int(s[j]), int(f[j])])
