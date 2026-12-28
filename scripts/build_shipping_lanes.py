"""data/shipping_lanes.js, the "Shipping lanes" menu.
usage: python build_shipping_lanes.py <Shipping_Lanes_v1.geojson> <repo> [--check]
Source: Benden, P. (2022), Global Shipping Lanes, https://doi.org/10.5281/zenodo.6361763
(https://github.com/newzealandpaul/Shipping-Lanes, data/Shipping_Lanes_v1.geojson).
--check compares with the file in the repository and writes nothing. Needs numpy.

Written again in December 2026 because the first version of this script was lost; the output is identical to the published file.
Format: per class, little-endian int16 columns of latitude and longitude in 1/100 degree; latitude 32767 ends a line."""
import base64, json, sys
import numpy as np

CLASSES = ["Major", "Middle", "Minor"]
E, T = "EIA", "TSS"      # U.S. EIA, World Oil Transit Chokepoints; IMO traffic separation scheme
CHOKE = [
    ("Strait of Hormuz", 26.55, 56.45, 9, E, "Between Oman and Iran; the exit from the Persian Gulf."),
    ("Strait of Malacca", 2.6, 101.2, 6, E, "Between Malaysia and Sumatra; the main link from the Indian Ocean to the South China Sea, ending at the Singapore Strait."),
    ("Suez Canal", 30.6, 32.33, 9, E, "Links the Mediterranean and the Red Sea (with the SUMED pipeline)."),
    ("Bab el-Mandeb", 12.6, 43.35, 10, E, "Between Yemen and Djibouti/Eritrea; the southern entrance to the Red Sea."),
    ("Danish Straits", 55.6, 11.4, 9, E, "Oresund, Great Belt and Little Belt: the exits from the Baltic Sea."),
    ("Turkish Straits", 40.7, 27.9, 9, E, "Bosporus and Dardanelles: the exit from the Black Sea."),
    ("Panama Canal", 9.1, -79.7, 10, E, "Links the Atlantic (Caribbean) and the Pacific."),
    ("Cape of Good Hope", -34.6, 18.6, 6, E, "The route around southern Africa, used when ships avoid or cannot use Suez."),
    ("Strait of Gibraltar", 35.95, -5.6, 10, T, "The entrance to the Mediterranean; IMO traffic separation scheme 'In the Strait of Gibraltar'."),
    ("Dover Strait", 51.0, 1.45, 10, T, "Between England and France; the first IMO-adopted traffic separation scheme, 'In the Strait of Dover and adjacent waters'."),
]


def b64(a):
    return base64.b64encode(np.asarray(a, "<i2").tobytes()).decode()


def build(src):
    lanes = {}
    for f in json.load(open(src, encoding="utf-8"))["features"]:
        la, lo = [], []
        for line in f["geometry"]["coordinates"]:
            p = np.rint(np.asarray(line, float)[:, :2] * 100).astype(int)
            p = p[np.r_[True, np.any(p[1:] != p[:-1], 1)]]      # points that round to the same place once
            la += p[:, 1].tolist() + [32767]; lo += p[:, 0].tolist() + [0]
        lanes[f["properties"]["Type"]] = dict(lat=b64(la), lon=b64(lo), n=len(la))
    return dict(classes=CLASSES, lanes={c: lanes[c] for c in CLASSES},
                chokepoints=[dict(zip(("name", "lat", "lon", "zoom", "src", "note"), c)) for c in CHOKE],
                source="Benden, P. (2022). Global Shipping Lanes [Data set]. Zenodo. https://doi.org/10.5281/zenodo.6361763 (from the CIA Map of the World's Oceans, 2012)")


if __name__ == "__main__":
    src, repo = sys.argv[1:3]; p = repo + "/data/shipping_lanes.js"
    s = "window.SHIPPING_LANES=" + json.dumps(build(src), separators=(",", ":")) + ";\n"
    if "--check" in sys.argv:
        old = open(p, encoding="utf-8").read(); same = old.strip() == s.strip()
        print("identical to the published file" if same else "DIFFERENT from the published file"); sys.exit(not same)
    open(p, "w", encoding="utf-8", newline="\n").write(s); print(p, len(s), "bytes")
