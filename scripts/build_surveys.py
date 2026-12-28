"""GLASS spectrum-survey playback data for the globe viewer.

usage: python build_surveys.py "<Spectrum Surveys folder>" "<OUT folder>"
       python build_surveys.py --areas-only "<OUT folder>"   (re-apply survey_areas.json to the files already built)
       python build_surveys.py --positions <iss_track.npz> <repo>   (put the ISS positions of build_iss_track.py into the
                                                             survey files and analyses already in data/surveys)
Names: each recording is named by the geographic area under its ISS ground track ("area"), from
  scripts/survey_areas.json (keyed by the recording's UTC start); the original folder-derived name stays in "label".
Reads (read-only) every SPECTRUM_<UTC>.ais capture under the folder, and <OUT>/iss_track.npz (from build_iss_track.py).
Writes <OUT>/viewer/data/surveys/index.js        list of recordings (small; loaded with the viewer)
       <OUT>/viewer/data/surveys/<id>.js         one per recording, loaded only when it is picked:
                                                 per-second ISS position + AIS channel levels, per-capture
                                                 summary, and a compact waterfall (PNG, data URL)
       <OUT>/surveys/surveys_summary.csv         one row per capture file
       <OUT>/surveys/recordings.json             one entry per recording (same as index.js)

File format (826-byte records for 400 bins; little-endian):
  u16 sync 0x536D, u32 unix s, u32 subsec (0), u16 nbins, u16 spectra/s, i16 lo dBm, i16 hi dBm,
  u32 start Hz, f32 bin Hz, then nbins u16 values 0..50, LOWER = STRONGER: dBm = hi - v*(hi-lo)/50.
Method
  * A recording is one survey folder (split if the receiver settings change inside it). Captures in it are
    concatenated by time; seconds with no capture are gaps.
  * Blank spectra: some captures have > 90% of all values pinned at 50 (the -130 dBm bottom of the scale) across
    the whole band, i.e. no usable receiver output. Those seconds get no level (gray in the viewer) and a
    recording that is mostly blank is flagged.
  * Spurs: in the other spectra, bins pinned at 50 in most of them (e.g. near 162.000 MHz) are internal spurs;
    they are left out of every measurement and drawn as background in the waterfall.
  * Each second: median spectrum of its ~25 spectra. Floor = median of the bins away from the AIS channels.
    AIS A / B level = mean (dB) over +/-5 kHz centered 4 kHz above 161.975 / 162.025 MHz (the payload's channel
    peaks sit ~4 kHz high), minus the floor. Bands without the AIS channels get "activity" instead: the 90th
    percentile bin above the floor.
  * ISS position each second from the track of build_iss_track.py (NASA's own position record).
  * Waterfall: 2 rows a second (mean dB of the spectra in each half second), at most 200 columns, 31 levels
    from floor-6 dB to floor+30 dB, 8-bit gray PNG (level 0 = no data).
  * Sharp waterfall for the viewer's pop-out window (<id>_hi.js, loaded only when the panel is popped out):
    every frequency bin, 4 rows a second, 61 levels over the same range (gray value = level x 4).
"""
import os, sys, io, json, base64, re, csv
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_iss_track import track_at             # noqa: E402

HDR = np.dtype([("sync", "<u2"), ("ts", "<u4"), ("sub", "<u4"), ("nb", "<u2"), ("sps", "<u2"),
                ("lo", "<i2"), ("hi", "<i2"), ("f0", "<u4"), ("bw", "<f4")])
AIS = (161.975e6, 162.025e6)
OFFSET, HALF = 4e3, 5e3
ROWS_PER_S, MAX_COLS, LEVELS, WF_LO, WF_HI = 2, 200, 31, -6.0, 30.0
HI_ROWS_PER_S, HI_LEVELS = 4, 61          # pop-out waterfall: every frequency bin, 4 rows a second, 61 levels


def read_capture(path):
    b = open(path, "rb").read()
    out, o = [], 0
    while o + HDR.itemsize <= len(b):
        h = np.frombuffer(b, HDR, 1, o)[0]
        if h["sync"] != 0x536D:
            o += 1
            continue
        nb = int(h["nb"]); rl = HDR.itemsize + 2 * nb
        if o + rl > len(b):
            break
        # read the run of records with this layout in one go
        k = 1
        while o + (k + 1) * rl <= len(b):
            h2 = np.frombuffer(b, HDR, 1, o + k * rl)[0]
            if h2["sync"] != 0x536D or (h2["nb"], h2["f0"], h2["bw"]) != (h["nb"], h["f0"], h["bw"]):
                break
            k += 1
        dt = np.dtype(HDR.descr + [("v", "<u2", (nb,))])
        out.append(np.frombuffer(b, dt, k, o).copy())
        o += k * rl
    return out


def cfg_key(r):
    return (int(r["nb"]), int(r["f0"]), float(r["bw"]))


def label_for(rel):
    p = [x for x in rel.replace("\\", "/").split("/") if x not in ("Spectrum Data", ".")]
    last = re.sub(r" - Flight$", "", re.sub(r"^(EU )?Spectrum Survey( Test)? - ", "", p[-1]))
    if p[0] == "Misc":
        kind = "EU test" if "EU" in rel else "FU test"
        return f"{kind} {last}"
    t = re.sub(r"^\d{4}-\d\d-\d\d ?", "", last).strip(" -")       # the date is shown separately
    t = re.sub(r"\s*-\s*\d{4}-\d\d-\d\d$", "", t)
    if re.fullmatch(r"\((\d+)\)", t):
        return "flight " + t[1:-1]
    t = re.sub(r"^\((.*)\)$", r"\1", t).replace("MHz,", "MHz, ").replace("  ", " ")
    if t.startswith("(") and ")" not in t:                      # folder names cut short on the Drive
        t = t[1:].rstrip(" &") + "…"
    return t or "survey"


def measure(spec, fr, spur):
    """spec: (..., nb) dBm. returns floor, A, B (dB above floor; nan if the band lacks the channel), activity"""
    chan = np.zeros(len(fr), bool)
    wins = []
    for fc in AIS:
        w = (np.abs(fr - (fc + OFFSET)) <= HALF) & ~spur
        if not w.any() and fr[0] <= fc + OFFSET <= fr[-1]:
            w = np.zeros(len(fr), bool); w[np.argmin(np.abs(fr - (fc + OFFSET)))] = True
        wins.append(w); chan |= (np.abs(fr - (fc + OFFSET)) <= HALF + 3e3)
    rest = ~spur & ~chan
    floor = np.median(spec[..., rest], axis=-1)
    lv = [spec[..., w].mean(-1) - floor if w.any() else np.full(np.shape(floor), np.nan) for w in wins]
    act = np.percentile(spec[..., ~spur], 90, axis=-1) - floor
    return floor, lv[0], lv[1], act


def build_recording(rid, label, folder, recs, files, npz):
    nb, f0, bw = cfg_key(recs[0])
    fr = f0 + bw * np.arange(nb)
    v = recs["v"]
    dbm = recs["hi"][:, None] - v * ((recs["hi"] - recs["lo"]) / 50.0)[:, None]
    blank = (v == 50).mean(1) > 0.9
    spur = (v[~blank] == 50).mean(0) > 0.5 if (~blank).any() else np.zeros(nb, bool)
    ts = recs["ts"].astype(np.int64)
    t0, t1 = int(ts.min()), int(ts.max())
    n = t1 - t0 + 1
    sec = ts - t0
    order = np.argsort(sec, kind="stable"); sec, dbm, blank = sec[order], dbm[order], blank[order]
    starts = np.searchsorted(sec, np.arange(n + 1))
    has_ais = all(fr[0] - bw <= fc + OFFSET <= fr[-1] + bw for fc in AIS)
    A = np.full(n, np.nan); B = np.full(n, np.nan); ACT = np.full(n, np.nan); FL = np.full(n, np.nan)
    rows = np.zeros((n * ROWS_PER_S, nb))
    rowok = np.zeros(n * ROWS_PER_S, bool)
    hrows = np.zeros((n * HI_ROWS_PER_S, nb), np.float32)
    hok = np.zeros(n * HI_ROWS_PER_S, bool)
    for s in range(n):
        a, b = starts[s], starts[s + 1]
        if b <= a:
            continue
        blk = dbm[a:b]
        good = ~blank[a:b]
        if good.mean() >= 0.5:
            fl, la, lb, ac = measure(np.median(blk[good], 0), fr, spur)
            FL[s], A[s], B[s], ACT[s] = fl, la, lb, ac
        else:
            fl = float(np.median(blk))
        k = b - a
        for r in range(ROWS_PER_S):
            part = blk[r * k // ROWS_PER_S:(r + 1) * k // ROWS_PER_S]
            if len(part):
                row = part.mean(0); row[spur] = fl
                rows[s * ROWS_PER_S + r] = row; rowok[s * ROWS_PER_S + r] = True
        for r in range(HI_ROWS_PER_S):
            part = blk[r * k // HI_ROWS_PER_S:(r + 1) * k // HI_ROWS_PER_S]
            if len(part):
                row = part.mean(0); row[spur] = fl
                hrows[s * HI_ROWS_PER_S + r] = row; hok[s * HI_ROWS_PER_S + r] = True
    fmed = float(np.nanmedian(FL)) if np.isfinite(FL).any() else -130.0
    g = int(np.ceil(nb / MAX_COLS)); cols = nb // g
    red = rows[:, :cols * g].reshape(len(rows), cols, g).mean(-1)
    lvl = np.clip(np.round((red - (fmed + WF_LO)) / (WF_HI - WF_LO) * (LEVELS - 1)) + 1, 1, LEVELS).astype(np.uint8)
    lvl[~rowok] = 0
    img = Image.fromarray(lvl * 8, "L")
    buf = io.BytesIO(); img.save(buf, "PNG", optimize=True)
    wf = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    hl = np.clip(np.round((hrows - (fmed + WF_LO)) / (WF_HI - WF_LO) * (HI_LEVELS - 1)) + 1, 1, HI_LEVELS).astype(np.uint8)
    hl[~hok] = 0
    buf = io.BytesIO(); Image.fromarray(hl * 4, "L").save(buf, "PNG", optimize=True)
    hi = {"id": rid, "wf": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"), "wf_cols": nb,
          "wf_rows_per_s": HI_ROWS_PER_S, "wf_levels": HI_LEVELS, "wf_scale": 4,
          "wf_f0_mhz": round(f0 / 1e6, 6), "wf_f1_mhz": round((f0 + bw * nb) / 1e6, 6)}
    lat, lon, alt = track_at(npz, np.arange(t0, t1 + 1))
    nm = lambda a: round(float(np.nanmedian(a)), 1) if np.isfinite(a).any() else None
    r1 = lambda a, d=1: [None if not np.isfinite(x) else round(float(x), d) for x in a]
    level = np.where(has_ais, np.fmax(A, B), ACT)
    summ = {
        "id": rid, "label": label, "folder": folder, "t0": t0, "t1": t1, "seconds": n,
        "covered_s": int(np.isfinite(A if has_ais else ACT).sum()), "captures": len(files),
        "f0_mhz": round(f0 / 1e6, 6), "f1_mhz": round((f0 + bw * nb) / 1e6, 6), "bin_hz": bw, "bins": nb,
        "spectra_per_s": int(recs["sps"][0]), "ais": bool(has_ais), "floor_dbm": round(fmed, 1),
        "blank_pct": round(float(blank.mean()) * 100, 1),
        "a_db": nm(A) if has_ais else None, "b_db": nm(B) if has_ais else None, "act_db": nm(ACT),
        "lat0": round(float(lat[0]), 2), "lon0": round(float(lon[0]), 2),
        "spurs_mhz": [round(x / 1e6, 4) for x in fr[spur]][:40],
    }
    rec = dict(summ, lat=r1(lat, 3), lon=r1(lon, 3), alt=r1(alt, 0), a=r1(A), b=r1(B), act=r1(ACT), level=r1(level),
               files=files, wf=wf, wf_cols=cols, wf_rows_per_s=ROWS_PER_S, wf_lo_db=WF_LO, wf_hi_db=WF_HI,
               wf_levels=LEVELS, wf_f0_mhz=round(f0 / 1e6, 6), wf_f1_mhz=round((f0 + bw * cols * g) / 1e6, 6),
               wf_hi=f"{rid}_hi.js", wf_hi_rows_per_s=HI_ROWS_PER_S, wf_hi_cols=nb)
    rec["_hi"] = hi
    return summ, rec


def file_summary(name, rel, recs):
    nb, f0, bw = cfg_key(recs[0]); fr = f0 + bw * np.arange(nb)
    v = recs["v"]; dbm = recs["hi"][:, None] - v * ((recs["hi"] - recs["lo"]) / 50.0)[:, None]
    blank = (v == 50).mean(1) > 0.9
    t0, t1 = int(recs["ts"].min()), int(recs["ts"].max())
    if blank.mean() > 0.5:
        return {"name": name, "folder": rel, "t0": t0, "seconds": t1 - t0 + 1, "records": len(recs),
                "f0_mhz": round(f0 / 1e6, 6), "bin_hz": bw, "bins": nb, "lo_dbm": int(recs["lo"][0]), "hi_dbm": int(recs["hi"][0]),
                "blank_pct": round(float(blank.mean()) * 100, 1), "floor_dbm": None, "a_db": None, "b_db": None, "act_db": None}
    spur = (v[~blank] == 50).mean(0) > 0.5
    fl, a, b, act = measure(np.median(dbm[~blank], 0), fr, spur)
    t0, t1 = int(recs["ts"].min()), int(recs["ts"].max())
    return {"name": name, "folder": rel, "t0": t0, "seconds": t1 - t0 + 1, "records": len(recs),
            "f0_mhz": round(f0 / 1e6, 6), "bin_hz": bw, "bins": nb, "lo_dbm": int(recs["lo"][0]), "hi_dbm": int(recs["hi"][0]),
            "blank_pct": round(float(blank.mean()) * 100, 1), "floor_dbm": round(float(fl), 1), "a_db": None if np.isnan(a) else round(float(a), 1),
            "b_db": None if np.isnan(b) else round(float(b), 1), "act_db": round(float(act), 1)}


VIEWER_MAX_BLANK = 70.0     # recordings with more than this % of blank spectra are left out of the viewer
                            # (they stay in recordings.json / surveys_summary.csv, flagged "in_viewer": false)
VIEWER_MIN_S = 60           # recordings shorter than a minute are left out of the survey list too (their files are kept)
VIEWER_HIDE = {              # left out of the survey list by choice (their files and analysis are kept locally)
    rid: "no transmissions, 92 s open-ocean test" for rid in ("s20", "s21", "s22", "s23", "s24", "s25")}
VIEWER_HIDE["s12"] = "68.7% blank, left out as not useful to readers"


def viewer_sync(out, recs):
    """write the viewer's index.js with the recordings worth showing; remove the generated files of the others"""
    vd = os.path.join(out, "viewer", "data", "surveys")
    for r in recs:
        short = r.get("seconds", 0) < VIEWER_MIN_S
        r["in_viewer"] = r["blank_pct"] <= VIEWER_MAX_BLANK and not short and r["id"] not in VIEWER_HIDE
        r.pop("viewer_note", None)
        if r["id"] in VIEWER_HIDE: r["viewer_note"] = VIEWER_HIDE[r["id"]]
        if r["blank_pct"] > VIEWER_MAX_BLANK:
            for fn in (r["id"] + ".js", r["id"] + "_hi.js"):
                if os.path.exists(os.path.join(vd, fn)):
                    os.remove(os.path.join(vd, fn))          # our own generated file, rebuilt from the source on demand
    shown = [r for r in recs if r["in_viewer"]]
    with open(os.path.join(vd, "index.js"), "w", encoding="utf-8") as fh:
        fh.write("window.SURVEYS=" + json.dumps(shown, separators=(",", ":")) + ";\n")
    for r in recs:
        if not r["in_viewer"]:
            why = (r["viewer_note"] if "viewer_note" in r else
                   f"{r['seconds']} s long" if r.get("seconds", 0) < VIEWER_MIN_S else f"{r['blank_pct']:.1f}% blank")
            print(f"  left out of the viewer: {r['id']} {r.get('area', r['label'])} ({r['label']}), {why}")
    return shown


AREAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "survey_areas.json")


def area_for(t0, label):
    import datetime as _dt
    m = json.load(open(AREAS, encoding="utf-8")) if os.path.exists(AREAS) else {}
    k = _dt.datetime.fromtimestamp(t0, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return m[k]["area"] if k in m else label


def apply_areas(out):
    """set "area" in the already-built index.js, <id>.js and recordings.json"""
    vd = os.path.join(out, "viewer", "data", "surveys")
    rp = os.path.join(out, "surveys", "recordings.json")
    recs = json.load(open(rp, encoding="utf-8"))
    for r in recs:
        r["area"] = area_for(r["t0"], r["label"])
        fp = os.path.join(vd, r["id"] + ".js")
        if not os.path.exists(fp):
            continue                                          # left out of the viewer
        txt = open(fp, encoding="utf-8").read()
        pre = "window.SURVEY_LOADED&&SURVEY_LOADED("; body = json.loads(txt[len(pre):txt.rindex(");")])
        body["area"] = r["area"]
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write(pre + json.dumps(body, separators=(",", ":")) + ");\n")
    viewer_sync(out, recs)
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, indent=1)
    for r in recs:
        print(f"{r['id']}  {r['label']}  ->  {r['area']}")


def set_positions(npz, repo):
    """new ISS positions for the files already in <repo>/data/surveys; prints how far they moved"""
    import datetime as dt, glob
    vd = os.path.join(repo, "data", "surveys"); far = 0

    def edit(fn, change):
        t = open(fn, encoding="utf-8", newline="").read(); a = min(i for i in (t.find("{"), t.find("[")) if i >= 0); o, b = json.JSONDecoder().raw_decode(t[a:]); change(o)
        q = json.dumps(o, separators=(",", ":")); assert len(q) > 100
        with open(fn, "w", encoding="utf-8", newline="") as fh: fh.write(t[:a] + q + t[a + b:])

    P = {}
    def recording(o):
        nonlocal far
        la, lo, al = track_at(npz, np.arange(o["t0"], o["t1"] + 1)); assert len(la) == len(o["lat"])
        d = 111.2 * np.hypot(la - o["lat"], ((lo - o["lon"] + 180) % 360 - 180) * np.cos(np.radians(la))); far = max(far, d.max()); print(o["id"], f"moved {np.median(d):.1f} km, at most {d.max():.1f}")
        P[o["id"]] = la, lo; o["lat"], o["lon"], o["alt"] = [round(float(x), 3) for x in la], [round(float(x), 3) for x in lo], [round(float(x), 0) for x in al]; o["lat0"], o["lon0"] = round(float(la[0]), 2), round(float(lo[0]), 2)

    def index(o):
        for r in o: r["lat0"], r["lon0"] = (round(float(v[0]), 2) for v in P[r["id"]])

    def analysis(o):
        la, lo = P[o["summary"]["id"]]
        def put(w, sec): k = int(min(max(sec, 0), len(la) - 1)); w["lat"], w["lon"] = round(float(la[k]), 2), round(float(lo[k]), 2)
        for x in o["summary"]["track"]: put(x, x["s"])
        for x in o["events"] + [o["summary"]["longest"]] * bool(o["summary"].get("longest")): put(x["where"], x["a"] + x["d"] / 2)

    for fn in sorted(glob.glob(os.path.join(vd, "s[0-9][0-9].js"))): edit(fn, recording)
    edit(os.path.join(vd, "index.js"), index)
    for fn in sorted(glob.glob(os.path.join(vd, "s[0-9][0-9]_analysis.js"))): edit(fn, analysis)
    print(f"farthest move {far:.1f} km")


def main(src, out):
    npz = os.path.join(out, "iss_track.npz")
    groups = {}
    for dp, dn, fn in os.walk(src):
        dn.sort()
        for f in sorted(fn):
            if f.lower().endswith(".ais"):
                groups.setdefault(os.path.relpath(dp, src), []).append(f)
    recordings, rows, rec_files = [], [], []
    for folder in sorted(groups, key=lambda k: min(groups[k])):
        parts = []                                    # (file summary, records) per capture, by layout
        for f in groups[folder]:
            for blk in read_capture(os.path.join(src, folder, f)):
                parts.append((f, blk))
        parts.sort(key=lambda x: int(x[1]["ts"][0]))
        # one recording per receiver layout used in the folder
        runs = []
        for f, blk in parts:
            k = cfg_key(blk[0])
            hit = [r for r in runs if r[0] == k]
            if not hit:
                runs.append([k, []]); hit = [runs[-1]]
            hit[0][1].append((f, blk))
        for k, items in runs:
            files = []
            for f, blk in items:
                fs = file_summary(f, folder, blk); rows.append(fs)
                files.append({key: fs[key] for key in ("name", "t0", "seconds", "a_db", "b_db", "act_db", "blank_pct")})
            label = label_for(folder) + (f" ({k[1] / 1e6:.1f} MHz part)" if len(runs) > 1 else "")
            rid = f"s{len(recordings) + 1:02d}"
            summ, rec = build_recording(rid, label, folder, np.concatenate([b for _, b in items]), files, npz)
            summ["area"] = rec["area"] = area_for(summ["t0"], label)
            recordings.append(summ); rec_files.append(rec)
            print(f"{rid} {folder[-48:]:48s} | {label[:34]:34s} {summ['seconds']:5d} s blank {summ['blank_pct']:5.1f}%  A {summ['a_db']} B {summ['b_db']} act {summ['act_db']}  wf {len(rec['wf']) / 1e3:.0f} kB")
    recordings.sort(key=lambda r: r["t0"])
    vd = os.path.join(out, "viewer", "data", "surveys"); os.makedirs(vd, exist_ok=True)
    for fn in os.listdir(vd):
        if fn.endswith(".js"):
            os.remove(os.path.join(vd, fn))                 # only our own generated files
    for rec in rec_files:
        hi = rec.pop("_hi")
        with open(os.path.join(vd, rec["id"] + "_hi.js"), "w", encoding="utf-8") as fh:
            fh.write("window.SURVEY_HI_LOADED&&SURVEY_HI_LOADED(" + json.dumps(hi, separators=(",", ":")) + ");\n")
        with open(os.path.join(vd, rec["id"] + ".js"), "w", encoding="utf-8") as fh:
            fh.write("window.SURVEY_LOADED&&SURVEY_LOADED(" + json.dumps(rec, separators=(",", ":")) + ");\n")
    viewer_sync(out, recordings)
    sd = os.path.join(out, "surveys"); os.makedirs(sd, exist_ok=True)
    with open(os.path.join(sd, "recordings.json"), "w", encoding="utf-8") as fh:
        json.dump(recordings, fh, indent=1)
    with open(os.path.join(sd, "surveys_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    tot = sum(os.path.getsize(os.path.join(vd, f)) for f in os.listdir(vd) if not f.endswith("_hi.js"))
    tot_hi = sum(os.path.getsize(os.path.join(vd, f)) for f in os.listdir(vd) if f.endswith("_hi.js"))
    big = max(os.path.getsize(os.path.join(vd, f)) for f in os.listdir(vd))
    print(f"pop-out waterfalls {tot_hi / 1e6:.1f} MB (largest file {big / 1e6:.2f} MB)")
    print(f"{len(recordings)} recordings from {len(set(r['folder'] + r['name'] for r in rows))} capture files; viewer data {tot / 1e6:.1f} MB")


if __name__ == "__main__":
    if sys.argv[1] == "--areas-only":
        apply_areas(sys.argv[2])
    elif sys.argv[1] == "--positions":
        set_positions(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1], sys.argv[2])
