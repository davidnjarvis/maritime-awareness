"""Build viewer data for the recordings under "RF Sweeps" (s32-s39), next to the "Spectrum Surveys" ones (s01-s31).
usage: python add_recordings.py "<GLASS Contract folder>" "<OUT folder>"
Then run build_survey_analysis.py and build_survey_stories.py with the same two folders."""
import os, sys, json
import numpy as np
from build_surveys import read_capture, cfg_key, file_summary, build_recording, label_for, load_tles, viewer_sync
J = "RF Sweeps\\Japan Sweeps\\"
NEW = [("s32", "RF Sweeps\\Animal Tracking Test - 163-165 MHz", "Eastern Atlantic → Europe → Kazakhstan"),
       ("s33", "RF Sweeps\\Avian Tracking Test - 150-155 MHz", "Germany → Ukraine → Caspian Sea"),
       ("s34", "RF Sweeps\\Europe Ham Radio - 144-146 MHz - 2017-04-06", "France → Balkans → Turkey"),
       ("s35", "RF Sweeps\\Tristan", "South Atlantic, past Tristan da Cunha"),
       ("s36", "RF Sweeps\\JapanPass_Test", "Caribbean Sea → Colombia → Brazil"),
       ("s37", J + "Japan_Sweep_1 - 2017-04-28-2154 - 162 MHz - 0.1 MH", "Sea of Japan → Japan → Kuril Islands"),
       ("s38", J + "Japan_Sweep_2 - 2017-05-02-1959 - 162 MHz - 1 MHz", "Indonesia → Japan → North Pacific"),
       ("s39", J + "Japan_Sweep_3 - 2017-05-03-1856 - 162 MHz - 2 MHz", "Indonesia → Philippines → North Pacific")]
SKIP = {"s35": {"SPECTRUM_2017-04-18T231515.ais"}}      # a 5-second capture left from another test, 5 minutes before the pass


def main(src, out):
    sats = load_tles(os.path.join(out, "iss_tle_used.txt")); vd = os.path.join(out, "viewer", "data", "surveys"); recs = []
    for rid, folder, area in NEW:
        d = os.path.join(src, folder.replace("\\", os.sep)); items = []
        for f in sorted(os.listdir(d)):
            if f.endswith(".ais") and f not in SKIP.get(rid, ()):
                items += [(f, b) for b in read_capture(os.path.join(d, f))]
        items.sort(key=lambda x: int(x[1]["ts"][0]))
        assert len({cfg_key(b[0]) for _, b in items}) == 1
        files = []
        for f, b in items:
            fs = file_summary(f, folder, b)
            files.append({k: fs[k] for k in ("name", "t0", "seconds", "a_db", "b_db", "act_db", "blank_pct")})
        label = label_for(folder)
        summ, rec = build_recording(rid, label, folder, np.concatenate([b for _, b in items]), files, sats)
        summ["area"] = rec["area"] = area
        if rid in SKIP: summ["own_span"] = True
        hi = rec.pop("_hi")
        for fn, w, o in ((rid + "_hi.js", "SURVEY_HI_LOADED", hi), (rid + ".js", "SURVEY_LOADED", rec)):
            with open(os.path.join(vd, fn), "w", encoding="utf-8") as fh:
                fh.write(f"window.{w}&&{w}(" + json.dumps(o, separators=(",", ":")) + ");\n")
        recs.append(summ); print({k: summ[k] for k in ("id", "label", "area", "t0", "seconds", "covered_s", "captures", "blank_pct", "ais", "floor_dbm", "a_db", "b_db", "act_db")})
    viewer_sync(out, recs)
    json.dump(recs, open(os.path.join(out, "surveys", "recordings.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
