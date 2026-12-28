"""
Short plain-language "story" for each spectrum-survey recording, written into the viewer's survey index.

Reads : the original GLASS spectrum captures (read-only), <OUT>/surveys/recordings.json
Writes: "story" (and "story_facts") in <OUT>/surveys/recordings.json, <OUT>/viewer/data/surveys/index.js and
        <OUT>/viewer/data/surveys/<id>.js; a table <OUT>/surveys/survey_stories.csv

usage: python build_survey_stories.py "<Spectrum Surveys folder>" <OUT>

What is measured, on the spectra that are not blank (a blank spectrum = >90% of bins at the bottom of the scale):
  * length: how long the recording ran (first to last spectrum);
  * AIS channels A (161.975 MHz) and B (162.025 MHz): the share of spectra in which the channel was busy: the
    median level of the bins within 5 kHz of the channel center at least 6 dB above that spectrum's noise floor
    (the median of all bins). An AIS burst (~10 kHz wide) lifts most of those bins, a narrow tone only one or
    two, so a steady tone sitting on a channel is not counted as traffic (it is reported separately: a bin whose
    20th-percentile level over time is >= 6 dB while the channel's median bin is not). AIS bursts last 26.7 ms, about one spectrum
    (25 spectra/s), so a channel that is busy in more than ~35% of spectra is rarely quiet: bursts from many ships
    land on top of each other (pile-ups) and most can't be decoded;
  * interference: steady carriers away from the AIS channels (bins at least 6 dB above the floor in 80% of the
    spectra, at least 12.5 kHz from a channel; the band edges, the receiver's own tone at the band center,
    162.000 MHz, and pinned bins are left out), and how much of the rest of the band carried bursts (>= 10 dB);
  * the sea under the ISS (the recording's "area", from build_surveys.py).
The keyed (Morse-like) pulse signal found by scanning every capture for regularly keyed narrow signals is added
as a note to the recording it was in (KEYED, below; evidence in REPORT.md).
"""
import os, sys, glob, json, csv
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_surveys import read_capture, viewer_sync

A_MHZ, B_MHZ = 161.975, 162.025

# Pictures shown in a recording's story (made by build_pulse_image.py), by recording start time
IMAGES = {
    "2016-12-07T16:28:15Z": dict(src="data/surveys/s16_pulse.png",
        alt="Waterfall cut-out: a column of evenly spaced short dashes at 162.35 MHz among other signals",
        caption="The keyed pulses near 162.35 MHz, 24 s of capture SPECTRUM_2016-12-07T164858 (time runs down; brighter = stronger)."),
}

# Found by the keyed-signal scan (per-bin power-series periodicity across all 462 captures, then checked by eye
# on waterfalls): a narrow (~7 kHz) on/off pulse train, ~0.5 s pulses every 1 s, later every 2 s, at
# 162.350 MHz falling slowly to 162.342 MHz, 16:47-16:54 UTC, clearest in SPECTRUM_2016-12-07T164858.ais.
KEYED = {
    "2016-12-07T16:28:15Z": (
        "A keyed, Morse-like pulse signal shows up near 162.35 MHz from 16:47 to 16:54 UTC: half-second pulses "
        "every second, later every two seconds, drifting slowly down in frequency (162.350 to 162.342 MHz). It is "
        "clearest in capture SPECTRUM_2016-12-07T164858.ais. It was identified at the time as a beacon or pulse "
        "transmitter on a CubeSat orbiting below the ISS (a UK CubeSat, as remembered); that identification is not "
        "confirmed from this data. The on/off pattern is not Morse code: every pulse lasts the same half second (there "
        "are no dashes), and each longer gap is exactly the length of one or more missing pulses, so it does not spell "
        "U, K or any other letters. (A Morse tone carried on an FM signal would not show as on/off in this spectrum, "
        "so that can't be ruled out.)"),
}


def dur_text(n):
    n = int(round(n))
    if n < 90:
        return f"{n} s"
    m, r = divmod(n, 60)
    return f"{m} min" + (f" {r} s" if r else "")


def measure(paths, f0_mhz, t0, t1):
    up_a = up_b = n = 0; tone_a = tone_b = 0
    busy = []; carriers = []; bwid = None
    for p in paths:
        for rec in read_capture(p):
            if abs(rec["f0"][0] / 1e6 - f0_mhz) > 1e-3:
                continue
            ts = rec["ts"].astype(np.int64)
            sel = (ts >= t0 - 1) & (ts <= t1 + 1)
            if not sel.any():
                continue
            rec = rec[sel]
            v = rec["v"]; keep = (v == 50).mean(1) < 0.9
            if keep.sum() < 10:
                continue
            lo = rec["lo"].astype(float)[:, None]; hi = rec["hi"].astype(float)[:, None]
            db = (hi - v * (hi - lo) / 50.0)[keep]
            rel = db - np.median(db, 1)[:, None]               # dB above this spectrum's noise floor
            q = np.percentile(rel, 20, axis=0)                 # each bin's own quiet level (a steady tone keeps it high)
            ex = rel - q                                       # rise above the quiet level: bursts, not steady tones
            nb = rel.shape[1]; bw = float(rec["bw"][0]); bwid = bw
            fr = rec["f0"][0] / 1e6 + bw * np.arange(nb) / 1e6
            near = lambda f, w: np.abs(fr - f) <= w
            ina, inb = near(A_MHZ, 0.005), near(B_MHZ, 0.005)
            k = len(rel)
            # channel level = median over the bins within 5 kHz of the channel center: an AIS burst (~10 kHz wide)
            # lifts most of them, a narrow tone only one or two. A channel is "busy" when that level is >= 6 dB.
            # A narrow tone on the channel = a bin whose quiet level is >= 6 dB while most of the channel's are not.
            if ina.any():
                up_a += int((np.median(rel[:, ina], 1) >= 6).sum())
                tone_a += k * bool(q[ina].max() >= 6 and np.median(q[ina]) < 6)
            if inb.any():
                up_b += int((np.median(rel[:, inb], 1) >= 6).sum())
                tone_b += k * bool(q[inb].max() >= 6 and np.median(q[inb]) < 6)
            n += k
            span = fr[-1] - fr[0]
            away = ~(near(A_MHZ, 0.0125) | near(B_MHZ, 0.0125))
            # left out as receiver artifacts: the band edges (outer 3%), the tone at the band center (162.000 MHz)
            # and bins pinned at the top or bottom of the scale
            art = (fr < fr[0] + 0.03 * span) | (fr > fr[-1] - 0.03 * span) | near(162.0, 0.005) \
                | ((v[keep] == 50).mean(0) >= 0.5) | ((v[keep] == 0).mean(0) >= 0.5)
            live = away & ~art
            if live.any():
                carriers.extend([round(float(x), 4) for x in fr[live][q[live] >= 6]])
                busy.append(((ex[:, live] >= 10).mean(), k))
    if n == 0:
        return None
    cs = sorted(set(carriers)); groups = []
    for f in cs:                                               # adjacent bins = one carrier
        if groups and f - groups[-1][-1] <= max(1.5 * bwid / 1e6, 0.003) + 1e-9:
            groups[-1].append(f)
        else:
            groups.append([f])
    busy_pct = 100 * sum(b * w for b, w in busy) / max(1, sum(w for _, w in busy)) if busy else None
    return dict(spectra=n, a_up=100 * up_a / n, b_up=100 * up_b / n, a_tone=bool(tone_a / n > 0.5), b_tone=bool(tone_b / n > 0.5),
                carriers=[round(float(np.mean(g)), 3) for g in groups], busy_pct=busy_pct)


def story(r, m):
    parts = []
    area = r.get("area") or r["label"]
    parts.append(f"{dur_text(r['seconds'])} recording, with the ISS over {area}.")
    if r.get("blank_pct", 0) >= 5:
        parts.append(f"{r['blank_pct']:.0f}% of the spectra are blank (nothing recorded), so only "
                     f"{dur_text(r['covered_s'])} carries data.")
    ham = r["f0_mhz"] > 140 and r["f1_mhz"] < 150
    if m and r["f0_mhz"] <= A_MHZ and r["f1_mhz"] >= B_MHZ:
        a, b = m["a_up"], m["b_up"]
        word = lambda x: ("almost never" if x < 2 else "now and then" if x < 10 else "often" if x < 35
                          else "much of the time" if x < 60 else "most of the time")
        if a < 2 and b < 2:
            parts.append(f"Both AIS channels stayed near the noise floor (busy in {a:.0f}% of spectra on A, "
                         f"{b:.0f}% on B): few ships were heard.")
        else:
            parts.append(f"AIS channel A was busy (at least 6 dB above the noise floor) {word(a)} ({a:.0f}% of "
                         f"spectra), channel B {word(b)} ({b:.0f}%).")
            hi_ = [c for c, x in (("A", a), ("B", b)) if x >= 35]
            if hi_:
                parts.append(("Channels A and B were" if len(hi_) == 2 else f"Channel {hi_[0]} was") +
                             " rarely quiet, so bursts from many ships piled on top of each other, which spoils most "
                             "of them for decoding.")
            elif max(a, b) >= 10 and abs(a - b) >= min(a, b) + 5:
                parts.append(f"Channel {'A' if a > b else 'B'} was clearly the busier of the two.")
        tones = [c for c, t in (("A", m["a_tone"]), ("B", m["b_tone"])) if t]
        if tones:
            parts.append(f"A narrow steady tone sat on channel {' and '.join(tones)} (interference or a receiver "
                         f"artifact), which can hide weak ships.")
    elif m and ham:
        parts.append(f"No AIS here: this covers the 2 m amateur band. {len(m['carriers'])} steady transmitters "
                     f"(probably repeaters and other fixed stations) stand out above the floor, and on average "
                     f"{m['busy_pct']:.0f}% of the band carried bursts of traffic.")
    pmr = 149 < r["f0_mhz"] and r["f1_mhz"] < 156
    if m and pmr:
        nc = len(m["carriers"])
        parts.append(f"No AIS here: this covers 150-155 MHz, land mobile radio in this part of the world. "
                     f"{nc} steady transmitter{'' if nc == 1 else 's'} stand{'s' if nc == 1 else ''} out above the floor, and on average "
                     f"{m['busy_pct']:.0f}% of the band carried bursts of traffic.")
    if m and not ham and not pmr:
        c = m["carriers"]
        if c:
            shown = ", ".join(f"{x:.3f}" for x in c[:4]) + (" …" if len(c) > 4 else "")
            parts.append(f"{len(c)} steady carrier{'s' if len(c) > 1 else ''} away from the AIS channels "
                         f"({shown} MHz): other transmitters or interference.")
        if m["busy_pct"] is not None and m["busy_pct"] >= 5:
            parts.append(f"Outside the AIS channels the band was busy too: on average {m['busy_pct']:.0f}% of it "
                         f"carried bursts 10 dB above the floor (land radio traffic or interference).")
    import datetime as _dt
    k = _dt.datetime.fromtimestamp(r["t0"], _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if k in KEYED:
        parts.append(KEYED[k])
    return " ".join(parts)


def main(src, out):
    rp = os.path.join(out, "surveys", "recordings.json")
    recs = json.load(open(rp, encoding="utf-8"))
    rows = []
    for r in recs:
        paths = sorted(glob.glob(os.path.join(src, r["folder"], "SPECTRUM_*.ais")))
        m = measure(paths, r["f0_mhz"], r["t0"], r["t1"]) if paths else None
        r["story"] = story(r, m)
        import datetime as _dt
        k = _dt.datetime.fromtimestamp(r["t0"], _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if k in IMAGES: r["story_img"] = IMAGES[k]
        else: r.pop("story_img", None)
        # detailed analysis (build_survey_analysis.py), where one has been made: link + its plain-language summary
        ap = os.path.join(out, "surveys", f"analysis_{r['id']}.json")
        if os.path.exists(ap):
            an = json.load(open(ap, encoding="utf-8"))
            r["analysis"] = dict(page=an["page"], text=an["story"])
        else:
            r.pop("analysis", None)
        r["story_facts"] = None if m is None else {k: (round(v, 1) if isinstance(v, float) else v) for k, v in m.items()}
        rows.append([r["id"], r.get("area", ""), r["seconds"], *(["", "", "", ""] if m is None else
                     [round(m["a_up"], 1), round(m["b_up"], 1), len(m["carriers"]),
                      None if m["busy_pct"] is None else round(m["busy_pct"], 1)]), r["story"]])
        print(r["id"], "|", r["story"], flush=True)
    vd = os.path.join(out, "viewer", "data", "surveys")
    for r in recs:
        fp = os.path.join(vd, r["id"] + ".js")
        if not os.path.exists(fp):
            continue
        txt = open(fp, encoding="utf-8").read()
        pre = "window.SURVEY_LOADED&&SURVEY_LOADED("; body = json.loads(txt[len(pre):txt.rindex(");")])
        body["story"] = r["story"]
        if r.get("story_img"): body["story_img"] = r["story_img"]
        if r.get("analysis"): body["analysis"] = r["analysis"]
        else: body.pop("analysis", None)
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write(pre + json.dumps(body, separators=(",", ":")) + ");\n")
    viewer_sync(out, recs)
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(recs, fh, indent=1)
    with open(os.path.join(out, "surveys", "survey_stories.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["id", "area", "seconds", "a_up_pct", "b_up_pct", "steady_carriers", "band_busy_pct", "story"])
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
