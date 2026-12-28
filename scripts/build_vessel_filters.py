"""data/vessel_meta.js, the detailed types and flag countries of the "Vessel type" menu.
usage: python build_vessel_filters.py <types.csv> <repo> [--check]
       python build_vessel_filters.py --export <repo> <types.csv>      writes types.csv out of the published file
types.csv has a header and two columns, mmsi and code: the AIS ship type (1-99) from each ship's own static messages, or 254 for
a ship typed only by the original GLASS software. It came out of decoding the raw AIVDM files, which are not in this
repository; --export gets back what was published. The countries are mid_countries.json (the ITU Table of Maritime Identification Digits,
https://www.itu.int/gladapp/Allocation/MIDs: [digits, short name, ITU name]). Needs numpy.

Written again in December 2026 because the first version of this script was lost; from the exported types.csv the output is
identical to the published file."""
import base64, csv, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def read(repo):
    s = open(repo + "/data/vessel_meta.js", encoding="utf-8").read(); return s, json.loads(s[s.index("=") + 1:s.rindex("}") + 1])


def build(p):
    t = {int(r["mmsi"]): int(r["code"]) for r in csv.DictReader(open(p, encoding="utf-8", newline=""))}; m = sorted(t); b64 = lambda a: base64.b64encode(a.tobytes()).decode()
    return dict(source_mid="ITU, Table of Maritime Identification Digits (MID), https://www.itu.int/gladapp/Allocation/MIDs",
                mids=json.load(open(HERE + "/mid_countries.json", encoding="utf-8")), mmsi=b64(np.array(m, "<i4")), code=b64(np.array([t[k] for k in m], "u1")))


if __name__ == "__main__":
    if sys.argv[1] == "--export":
        d = read(sys.argv[2])[1]
        with open(sys.argv[3], "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(["mmsi", "code"]); w.writerows(zip(np.frombuffer(base64.b64decode(d["mmsi"]), "<i4").tolist(), base64.b64decode(d["code"])))
        sys.exit()
    src, repo = sys.argv[1:3]; D = build(src)
    if "--check" in sys.argv:
        same = read(repo)[1] == D; print("identical to the published file" if same else "DIFFERENT from the published file"); sys.exit(not same)
    s = "window.VESSEL_META=" + json.dumps(D, separators=(",", ":"), ensure_ascii=False) + ";\n"
    open(repo + "/data/vessel_meta.js", "w", encoding="utf-8", newline="\n").write(s); print(len(s), "bytes")
