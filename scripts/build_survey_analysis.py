"""
Detailed analysis of ONE spectrum survey (pilot): what each band, transmission and pulse in it likely is.

usage: python build_survey_analysis.py "<Spectrum Surveys folder>" "<OUT folder>" [recording ids, default s06]
       Done so far: s06 (pilot), batch 1: s03 s15 s16 s18 s27, batch 2: s28 s29 (1 MHz) s07 s08 s09 (0.1 MHz),
       batch 3: s01 s02 s12 s26 s13 (0.1 MHz), batch 4: s20-s25 (0.1 MHz tests), s30 (156-162.5 MHz) and s31
       (144-148 MHz): all 24 recordings that were in the viewer's list. s20-s25 have since been left out of the list
       (build_surveys.VIEWER_HIDE); their pages stay local and are not published.
       Band plans (PLAN, picked from the recording's frequencies): "ais" = the marine coast-station side and AIS
       (below); "marine" (s30) adds the ship side and simplex channels 156.025-157.425 MHz (ITU RR Appendix 18:
       ch 01-28 on 156.050 + 0.05 (n-1), ch 60-88 on 156.025 + 0.05 (n-60); duplex coast stations 4.6 MHz higher;
       ch 16 distress/calling, ch 70 DSC), land mobile in between; "ham" (s31) is the North American 2 m band plan
       (ARRL) on a 10 kHz raster, noting APRS 144.390 MHz and the ISS's own station on 145.800/145.825 MHz.
       Recordings not in the viewer's survey list (shorter than a minute, e.g. s04, or mostly blank) are skipped.

Reads (read-only) the recording's SPECTRUM_*.ais captures (folder from <OUT>/surveys/recordings.json),
<OUT>/viewer/data/surveys/<id>.js (per-second ISS position) and <OUT>/viewer/lib/world.js (country outlines).
Writes <OUT>/viewer/data/surveys/<id>_analysis.png   full waterfall, every bin, 4 rows a second (max of each 1/4 s)
       <OUT>/viewer/data/surveys/<id>_analysis.js    bands, channels and transmissions for the page
       <OUT>/viewer/survey_<id>.html                 the analysis page (hover / click a band or a transmission),
                                                     from scripts/survey_analysis_template.html
       <OUT>/surveys/analysis_<id>.json              summary, read by build_survey_stories.py for the story

Method (all levels in dB above each spectrum's own noise floor = its median bin)
  * Receiver artefacts are left out: the tone at the band centre (the tuning frequency, 162.000 MHz here) and the
    outer 3% at each band edge. Earlier versions counted the centre tone as a busy ch 28.
  * Values at the bottom of the scale are kept (they mean no signal above -130 dBm); only blank spectra (> 90% at
    the bottom across the band, no receiver output) are left out.
  * Channel plan, 25 kHz raster (the payload's channel peaks sit up to ~4 kHz high, the ISS Doppler shift is up to
    +/-3.7 kHz, so a signal within 6 kHz of a channel centre counts as on it):
      161.500-161.950 and 162.000 MHz  marine VHF coast-station channels 18-28 / 78-88 (ITU RR Appendix 18):
                                       the shore side of duplex ship-to-shore channels (ship side = 4.6 MHz lower).
                                       161.950 / 162.000 are also the new ASM data channels 2027 / 2028.
      161.975 / 162.025 MHz            AIS 1 / AIS 2 (channels 87B / 88B)
      above 162.0375 MHz               not a maritime band: land mobile radio (in Europe and around the
                                       Mediterranean: business, utility, transport and public-safety radio).
                                       (In North America 162.400-162.550 MHz is NOAA Weather Radio; not in this pass.)
  * Transmissions: each channel's level (highest bin within +/-5 kHz) is smoothed with a 0.28 s running median
    (single AIS-length bursts and noise drop out), then hysteresis: starts at >= 8 dB, lasts while >= 5 dB, gaps
    up to 0.6 s are bridged (never across a gap between captures), and only those lasting >= 1 s are kept. Timing then says what kind of use it is:
    1-60 s = push-to-talk length (a call or reply, most likely voice); > 60 s = a long or continuous carrier
    (a station keyed for minutes, a repeater/broadcast, or several stations on one channel, since the ISS hears
    a circle about 4,500 km across).
  * Short bursts: raw runs >= 8 dB of 1-2 spectra (<= 80 ms) per channel; on AIS channels these are AIS bursts.
  * Off-raster activity (> 6 kHz from every 25 kHz channel) and wideband events (> 40% of the band up at once)
    are reported as unknown / undefined.
  * Where from: the ISS position at the middle of each transmission (sub-satellite point, country from the
    viewer's world map); the transmitter is somewhere within about 2,300 km of it (the radio horizon).
"""
import os, sys, json, glob, re, warnings
import datetime as dt
import numpy as np
from PIL import Image
warnings.filterwarnings("ignore", category=RuntimeWarning)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_surveys import read_capture        # noqa: E402

ROWS = 4                 # waterfall rows a second
LO, HI = -6.0, 30.0      # waterfall colour range, dB above floor
TOL_KHZ = 6.0
START_DB, STAY_DB, GAP_S, MIN_S, SMOOTH = 8.0, 5.0, 0.6, 1.0, 7
LONG_S = 60.0
# signals already identified by hand: (recording, f0, f1 MHz, UTC start, UTC end, text)
KNOWN = [("s16", 162.335, 162.362, "16:47:00", "16:55:00",
          "The keyed pulse train described in this survey's story: half-second pulses every second (later every two "
          "seconds), drifting from 162.350 to 162.342 MHz. Identified at the time as a beacon on a CubeSat below the "
          "ISS; not confirmed from this data. Not Morse code.")]
NOAA = (162.3875, 162.5625)    # NOAA Weather Radio channels 162.400-162.550 MHz (US and its territories)


# ---------------------------------------------------------------- channel plan
LAND0 = 162.050          # land mobile raster starts here (12.5 kHz channels)


PLAN = "ais"    # set per recording in main(): "ais" (161.5-162.5 MHz and the 0.1 MHz AIS recordings),
                # "marine" (156-162.5 MHz: ship side as well) or "ham" (144-148 MHz, the 2 m amateur band)

# ITU RR Appendix 18: channels 01-28 are on 156.050 + 0.05 (n-1) MHz, 60-88 on 156.025 + 0.05 (n-60) MHz (ship side).
# Duplex channels: the coast station transmits 4.6 MHz higher. The rest are simplex (ship and coast on one frequency).
DUPLEX = set(range(1, 6)) | {7} | set(range(18, 29)) | set(range(60, 67)) | set(range(78, 89))
SHIP_NOTE = {16: "international distress, safety and calling channel",
             70: "digital selective calling (DSC): short digital distress and call bursts, no voice",
             6: "intership safety and search-and-rescue coordination",
             13: "bridge-to-bridge navigation safety (ships manoeuvring near each other)",
             15: "on-board communications (low power)", 17: "on-board communications (low power)",
             75: "guard channel next to ch 16, also long-range AIS (message 27)",
             76: "guard channel next to ch 16, also long-range AIS (message 27)",
             87: "ship side of ch 87 (AIS 1 is its B half, 161.975 MHz)", 88: "ship side of ch 88 (AIS 2 is its B half, 162.025 MHz)"}
# 2 m amateur band plan, North America (ARRL band plan; the ISS was over Mexico, the US, Canada and the Labrador Sea)
HAM_PLAN = [(144.000, 144.100, "CW and moonbounce (EME)"), (144.100, 144.275, "SSB and CW weak signal (144.200 calling)"),
            (144.275, 144.300, "Propagation beacons"), (144.300, 144.500, "Satellite (OSCAR) sub-band and new modes; 144.390 MHz is APRS packet in North America"),
            (144.500, 144.600, "Linear translator inputs"), (144.600, 144.900, "FM repeater inputs"),
            (144.900, 145.100, "Weak signal and FM simplex; 145.01-145.09 packet"), (145.100, 145.200, "Linear translator outputs"),
            (145.200, 145.500, "FM repeater outputs"), (145.500, 145.800, "Miscellaneous and experimental modes"),
            (145.800, 146.000, "Satellite (OSCAR) sub-band: the ISS's own amateur station sends voice on 145.800 MHz and APRS packet on 145.825 MHz"),
            (146.000, 146.400, "FM repeater inputs"), (146.400, 146.600, "FM simplex (146.520 MHz is the national simplex calling frequency)"),
            (146.600, 147.400, "FM repeater outputs"), (147.400, 147.600, "FM simplex"), (147.600, 148.000, "FM repeater inputs")]


# 2 m amateur band plan, IARU Region 1 (Europe, Africa, Middle East, northern Asia): IARU R1 VHF band plan
HAM_EU = [(144.000, 144.025, "Satellite downlinks"), (144.025, 144.100, "CW (144.050 calling)"),
          (144.100, 144.150, "CW and digital weak signal, moonbounce"), (144.150, 144.400, "SSB weak signal (144.300 centre of activity)"),
          (144.400, 144.500, "Beacons"), (144.500, 144.794, "All modes: image, data"),
          (144.794, 144.975, "Digital communications; 144.800 MHz is APRS packet in Europe"),
          (144.975, 145.194, "FM repeater inputs"), (145.194, 145.206, "Space communication"),
          (145.206, 145.575, "FM simplex (145.500 calling)"), (145.575, 145.794, "FM repeater outputs"),
          (145.794, 145.806, "Space communication: the ISS's own amateur station sends voice on 145.800 MHz"),
          (145.806, 146.000, "Satellites; the ISS's own amateur station sends APRS packet on 145.825 MHz")]
HAM_R1 = False           # set in main(): the Region 1 band ends at 146 MHz
# 150-155 MHz in ITU Region 1 (European Common Allocation table, ERC Report 25): land mobile throughout
PMR_PLAN = [(150.000, 150.050, "Mobile and mobile-satellite uplinks"), (150.050, 153.000, "Land mobile radio (also a radio astronomy band)"),
            (153.000, 154.000, "Land mobile radio, base stations"), (154.000, 155.010, "Land mobile radio")]
RAIL = {151.775, 151.825, 151.875}      # Russian train radio (main channel 151.825 MHz)


def ship_ch(f):
    n = round((f - 156.000) / 0.025)
    return n // 2 if n % 2 == 0 else 60 + (n - 1) // 2


def raster(f0, f1):
    """channel centres in the band: 25 kHz marine raster up to 162.025 MHz, 12.5 kHz land mobile raster above"""
    if PLAN == "pmr":
        return [x for x in (round(150.000 + 0.0125 * k, 4) for k in range(401)) if f0 - 0.003 <= x <= f1 + 0.003]
    if PLAN == "ham" and HAM_R1:
        return [x for x in (round(144.000 + 0.0125 * k, 4) for k in range(161)) if f0 - 0.003 <= x <= f1 + 0.003]
    if PLAN == "ham":
        c = [round(144.000 + 0.010 * k, 3) for k in range(401)]
        return [x for x in c if f0 - 0.003 <= x <= f1 + 0.003]
    if PLAN == "marine":
        c = [round(156.025 + 0.025 * j, 4) for j in range(57)]                       # ship side and simplex
        c += [round(157.4375 + 0.0125 * k, 4) for k in range(254)]                    # land mobile 157.44-160.60
        c += [round(160.625 + 0.025 * j, 4) for j in range(57)]                       # coast side
        c += [round(LAND0 + 0.0125 * k, 4) for k in range(37)]
        return sorted(x for x in c if f0 - 0.003 <= x <= f1 + 0.003)
    c = [round(161.500 + 0.025 * j, 4) for j in range(22)] + [round(LAND0 + 0.0125 * k, 4) for k in range(77)]
    c += [round(160.975 + 0.025 * j, 4) for j in range(21)]        # below ch 18: not a marine duplex block
    c += [round(161.5125 + 0.025 * j, 4) for j in range(21)]       # between marine channels: off the raster
    return sorted(x for x in c if f0 - 0.003 <= x <= f1 + 0.003)


def channel(fc):
    """channel centre -> dict(kind, ch, name, service, ship_mhz)"""
    if PLAN == "pmr":
        sub = next((t for a, z, t in PMR_PLAN if a <= fc < z), PMR_PLAN[-1][2])
        return dict(kind="land", fc=fc, ch="", name=f"{fc:.4f} MHz".replace("0 MHz", " MHz"),
                    service=sub + ("; also a Russian railway train-radio channel" + (" (the main one)" if fc == 151.825 else "") if fc in RAIL else ""))
    if PLAN == "ham":
        plan = HAM_EU if HAM_R1 else HAM_PLAN
        sub = next((t for a, z, t in plan if a <= fc < z), plan[-1][2])
        d = dict(kind="ham", fc=round(fc, 4), ch="", name=(f"{fc:.4f} MHz".replace("0 MHz", " MHz") if HAM_R1 else f"{fc:.3f} MHz"), service=f"2 m amateur band: {sub}")
        if abs(fc - 145.800) < 0.004 or abs(fc - 145.830) < 0.004 or abs(fc - 145.820) < 0.004 or abs(fc - 145.825) < 0.001:
            d["service"] += ". The ISS's own amateur radio station (ARISS) transmits here, a few metres from this receiver"
        return d
    if PLAN in ("marine", "ais") and fc < 161.4875:
        if fc < 157.43:
            ch = ship_ch(fc)
            note = SHIP_NOTE.get(ch, "")
            kind = "ship"
            if ch in DUPLEX:
                svc = f"Marine VHF ch {ch:02d}, ship side (the coast station answers on {fc + 4.6:.3f} MHz)"
            else:
                svc = f"Marine VHF ch {ch:02d}, simplex: ships and coast stations on the same frequency"
            return dict(kind=kind, fc=round(fc, 4), ch=f"{ch:02d}", name=f"Marine ch {ch:02d}" + (" ship side" if ch in DUPLEX else ""),
                        service=svc + (f"; {note}" if note else ""))
        if 160.6 <= fc:
            ch = ship_ch(fc - 4.6)
            if ch in DUPLEX:
                return dict(kind="coast", fc=round(fc, 4), ch=f"{ch:02d}", name=f"Marine ch {ch:02d} coast", ship_mhz=round(fc - 4.6, 4),
                            service=f"Marine VHF coast-station side of duplex channel {ch:02d} (ships transmit on {fc - 4.6:.3f} MHz)")
            return dict(kind="land", fc=fc, ch="", name=f"{fc:.4f} MHz".replace("0 MHz", " MHz"),
                        service="Between the marine coast-station blocks (its ship-side twin is a simplex channel): "
                                "land mobile or other use, not a marine channel")
        return dict(kind="land", fc=fc, ch="", name=f"{fc:.4f} MHz".replace("0 MHz", " MHz"),
                    service="Land mobile radio between the marine ship and coast blocks (not a maritime band)")
    if PLAN == "ais" and fc < LAND0 - 0.006 and abs((fc - 161.500) / 0.025 - round((fc - 161.500) / 0.025)) > 0.25:
        return dict(kind="off", fc=fc, ch="", name=f"{fc:.4f} MHz (between channels)",
                    service="Between the 25 kHz marine channels: not a standard marine frequency")
    if fc >= LAND0 - 1e-6:
        return dict(kind="land", fc=fc, ch="", name=f"{fc:.4f} MHz".replace("0 MHz", " MHz"),
                    service="Land mobile radio (not a maritime band)")
    j = round((fc - 161.500) / 0.025)
    ch = 18 + j // 2 if j % 2 == 0 else 78 + (j - 1) // 2
    ship = round(fc - 4.6, 4)
    if j == 19:
        return dict(kind="ais", fc=round(fc, 4), ch="87B", name="AIS 1 (ch 87B)", ship_mhz=ship,
                    service="AIS channel A: ship position reports")
    if j == 21:
        return dict(kind="ais", fc=round(fc, 4), ch="88B", name="AIS 2 (ch 88B)", ship_mhz=ship,
                    service="AIS channel B: ship position reports")
    d = dict(kind="coast", fc=round(fc, 4), ch=str(ch), name=f"Marine ch {ch}" + (" coast" if PLAN == "marine" else ""), ship_mhz=ship,
             service=f"Marine VHF coast-station side of duplex channel {ch} (ships transmit on {ship:.3f} MHz)")
    if j in (18, 20):
        d["service"] += f"; also ASM data channel {2027 if j == 18 else 2028}"
        d["asm"] = True
    if j == 20:
        d["service"] += "; the receiver also has a spur here"
    return d


# ---------------------------------------------------------------- where the ISS was
def load_world(path):
    s = open(path, encoding="utf-8").read()
    parts = re.split(r"window\.(\w+)=", s)
    topo = dict((n, json.loads(b.strip().rstrip(";"))) for n, b in zip(parts[1::2], parts[2::2]))["WORLD_COUNTRIES"]
    sc, tr = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for a in topo["arcs"]:
        q = np.cumsum(np.array(a, float), 0)
        arcs.append(np.c_[q[:, 0] * sc[0] + tr[0], q[:, 1] * sc[1] + tr[1]])

    def ring(ix):
        pts = []
        for i in ix:
            a = arcs[i] if i >= 0 else arcs[~i][::-1]
            pts.append(a if not pts else a[1:])
        return np.concatenate(pts)
    out = []
    for g in topo["objects"]["countries"]["geometries"]:
        polys = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]] if g["type"] == "Polygon" else []
        out.append((g.get("properties", {}).get("name", ""), [[ring(r) for r in p] for p in polys]))
    return out


def inside(r, lon, lat):
    x, y = r[:, 0], r[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    c = ((y > lat) != (y2 > lat)) & (lon < (x2 - x) * (lat - y) / np.where(y2 == y, 1e-12, y2 - y) + x)
    return c.sum() % 2 == 1


def place(world, lat, lon):
    for name, polys in world:
        for p in polys:
            if inside(p[0], lon, lat) and not any(inside(h, lon, lat) for h in p[1:]):
                return name
    return None


_NAMER = None


def get_namer(out):
    """sea names from Natural Earth marine areas (public domain), as in the Insights panel"""
    global _NAMER
    if _NAMER is None:
        from build_insights import Namer
        _NAMER = Namer(os.path.join(out, "sea_routes", "naturalearth"))
    return _NAMER


def sea_name(lat, lon):
    """rough sea names for the sub-satellite point when it is not over land"""
    if 40.5 <= lat <= 47.5 and 27 <= lon <= 42:
        return "the Black Sea"
    if 30 <= lat <= 46 and -6 <= lon <= 36.5:
        return "the Mediterranean"
    if 36 <= lat <= 47.5 and 46.5 <= lon <= 55:
        return "the Caspian Sea"
    return "open sea"


# ---------------------------------------------------------------- helpers
def runs(mask):
    d = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return np.where(d == 1)[0], np.where(d == -1)[0]


def run_median(x, k):
    pad = k // 2
    xp = np.pad(x, (pad, pad), mode="edge")
    w = np.lib.stride_tricks.sliding_window_view(xp, k)
    return np.median(w, axis=1)


def hms(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def utc(t0, s):
    return dt.datetime.fromtimestamp(t0 + s, dt.timezone.utc).strftime("%H:%M:%S")


# ---------------------------------------------------------------- main
def main(src, out, rid):
    recs = json.load(open(os.path.join(out, "surveys", "recordings.json"), encoding="utf-8"))
    R = next(r for r in recs if r["id"] == rid)
    files = sorted(glob.glob(os.path.join(src, R["folder"], "*.ais")))
    parts = [x for f in files for x in read_capture(f)]
    r = np.concatenate(parts)
    r = r[np.argsort(r["ts"], kind="stable")]
    if R.get("own_span"):      # a stray capture from another test sits in this folder: keep to the recording's own time span
        r = r[(r["ts"] >= R["t0"]) & (r["ts"] <= R["t1"])]
    nb, f0, bw = int(r["nb"][0]), float(r["f0"][0]), float(r["bw"][0])
    fr = (f0 + bw * np.arange(nb)) / 1e6
    global PLAN, HAM_R1
    HAM_R1 = fr[-1] < 146.01
    PLAN = "ham" if fr[-1] < 150 else "pmr" if fr[-1] < 156 else ("marine" if fr[0] < 160 else "ais")
    v = r["v"]
    db = r["hi"][:, None] - v * ((r["hi"] - r["lo"]) / 50.0)[:, None]
    blank = (v == 50).mean(1) > 0.9
    # A value at the bottom of the scale (50 = -130 dBm) just means "no signal above the scale's floor"; in quiet
    # surveys most bins sit there most of the time, so no bin is left out for it (only fully blank spectra are).
    # Receiver artefacts, left out of every measurement and shaded in the waterfall (as in build_survey_stories.py):
    # the receiver's own tone at the frequency it was tuned to (the band centre, 162.000 MHz in these recordings;
    # one bin wide and present all the time, wherever the ISS was) and the outer 3% at each band edge.
    span = fr[-1] - fr[0]
    centre = (fr[0] + fr[-1] + bw / 1e6) / 2
    # (+/-5.5 kHz is left out around it, as in the stories)
    ctw = 0.0055   # its skirt reaches a few kHz either side in every recording, so ch 28 (162.000 MHz) can't be measured
    spur = (np.abs(fr - centre) <= ctw) | (fr < fr[0] + 0.03 * span) | (fr > fr[-1] - 0.03 * span)
    t0 = int(r["ts"].min())
    # time of each spectrum: its second plus its place inside that second
    ts = r["ts"].astype(np.int64) - t0
    t = ts.astype(float)
    for s in np.unique(ts):
        ix = np.where(ts == s)[0]
        t[ix] = s + np.arange(len(ix)) / len(ix)
    nsec = int(ts.max()) + 1
    floor = np.median(db[:, ~spur], 1)
    rel = db - floor[:, None]
    rel[blank] = np.nan
    # Steady narrow tones: a bin up (>= START_DB) in more than 97% of the spectra while the bins a few kHz either
    # side are mostly quiet. No station keys a channel for the whole pass wherever the ISS is (they show up over
    # the open ocean too), so they are interference or the receiver's own spurs: left out like the centre tone.
    with np.errstate(all="ignore"):
        occ = np.nanmean(rel >= START_DB, 0)
    k3 = max(2, int(np.ceil(3000 / bw)))
    side = np.maximum(np.r_[occ[k3:], np.zeros(k3)], np.r_[np.zeros(k3), occ[:-k3]])
    tone = (occ > 0.97) & (side < 0.5)
    tone = tone | np.r_[tone[1:], False] | np.r_[False, tone[:-1]]
    spur = spur | tone
    ts0, te0 = runs(tone)
    tone_mhz = [round(float(fr[(a + b - 1) // 2]), 4) for a, b in zip(ts0, te0)]
    rel[:, spur] = np.nan
    sps = len(t) / nsec
    # recordings are made of separate captures with gaps between them: a transmission never runs across a gap
    brk = np.r_[False, np.diff(t) > 1.0]

    # ---- waterfall image (max of each quarter second)
    nrow = nsec * ROWS
    row = np.minimum((t * ROWS).astype(int), nrow - 1)
    img = np.full((nrow, nb), np.nan)
    for k in range(nrow):
        ix = np.where(row == k)[0]
        if len(ix):
            with np.errstate(all="ignore"):
                img[k] = np.nanmax(rel[ix], 0)
    import matplotlib
    cm = matplotlib.colormaps["inferno"]
    z = np.clip((np.nan_to_num(img, nan=LO) - LO) / (HI - LO), 0, 1)
    rgb = (cm(z)[..., :3] * 255).astype(np.uint8)
    rgb[:, spur] = (28, 34, 52)
    os.makedirs(os.path.join(out, "viewer", "data", "surveys"), exist_ok=True)
    png = os.path.join(out, "viewer", "data", "surveys", f"{rid}_analysis.png")
    Image.fromarray(rgb).save(png, optimize=True)

    # ---- ISS position each second and the place under it
    sv = open(os.path.join(out, "viewer", "data", "surveys", f"{rid}.js"), encoding="utf-8").read()
    sv = json.loads(sv[sv.index("(") + 1: sv.rindex(")")])
    lat, lon = np.array(sv["lat"], float), np.array(sv["lon"], float)
    world = load_world(os.path.join(out, "viewer", "lib", "world.js"))
    namer = get_namer(out)
    place_cache = {}

    def where(sec):
        sec = int(min(max(sec, 0), len(lat) - 1))
        if sec not in place_cache:
            p = place(world, lat[sec], lon[sec])
            place_cache[sec] = p or namer(lat[sec], lon[sec])
        return dict(lat=round(float(lat[sec]), 2), lon=round(float(lon[sec]), 2), over=place_cache[sec])
    track = [dict(s=s, **where(s)) for s in range(0, nsec, 30)]

    # ---- channels
    chans = []
    for fc in raster(fr[0], fr[-1]):
        info = channel(fc)
        half = {"land": 0.0039, "off": 0.0026}.get(info["kind"], 0.0051)
        w = (np.abs(fr - fc) <= half) & ~spur
        if not w.any():
            continue
        with np.errstate(all="ignore"):
            lv = np.nanmax(rel[:, w], 1)
        ok = ~np.isnan(lv)
        lv0 = np.nan_to_num(lv, nan=-99)
        raw_on = lv0 >= START_DB
        s0, e0 = runs(raw_on)
        short = int(np.sum((e0 - s0) <= 2))
        sm = run_median(lv0, SMOOTH)
        # hysteresis
        on = np.zeros(len(sm), bool)
        state = False
        for i, x in enumerate(sm):
            state = x >= START_DB or (state and x >= STAY_DB and not brk[i])
            on[i] = state
        s1, e1 = runs(on)
        cut = np.where(brk)[0]   # split runs that span a gap between captures
        ss, ee = [], []
        for a, b in zip(s1, e1):
            for c in cut[(cut > a) & (cut < b)]:
                ss.append(a); ee.append(c); a = c
            ss.append(a); ee.append(b)
        s1, e1 = np.array(ss, int), np.array(ee, int)
        tx = []
        for a, b in zip(s1, e1):
            if tx and t[a] - t[tx[-1][1] - 1] <= GAP_S and not brk[tx[-1][1]:a + 1].any():
                tx[-1][1] = b
            else:
                tx.append([a, b])
        txs = []
        for a, b in tx:
            dur = t[b - 1] - t[a] + 1 / sps
            if dur < MIN_S:
                continue
            seg = lv0[a:b]
            # width: bins within 6 dB of the peak in the transmission's mean spectrum
            with np.errstate(all="ignore"):
                ms = np.nanmean(rel[a:b], 0)
            near = np.abs(fr - fc) <= (0.0126 if info["kind"] in ("coast", "ais", "ship") else 0.0076)
            pk = np.nanmax(np.where(near, ms, np.nan))
            wid = int(np.sum(near & (ms >= pk - 6))) * bw / 1e3
            txs.append(dict(a=round(float(t[a]), 2), d=round(float(dur), 2), lvl=round(float(np.median(seg)), 1),
                            pk=round(float(seg.max()), 1), w=round(wid, 1)))
        chans.append(dict(fc=round(fc, 4), info=info, duty=round(float(raw_on[ok].mean() * 100), 1),
                          short=short, lvl=round(float(np.median(lv0[raw_on])) if raw_on.any() else 0, 1), tx=txs))

    # one signal can show on two neighbouring channels 12.5 kHz apart: keep the stronger copy
    for c1, c2 in zip(chans, chans[1:]):
        if c2["fc"] - c1["fc"] > 0.0126:
            continue
        for x in list(c1["tx"]):
            for y in list(c2["tx"]):
                ov = min(x["a"] + x["d"], y["a"] + y["d"]) - max(x["a"], y["a"])
                if ov > 0.5 * min(x["d"], y["d"]):
                    lose = (c1, x) if x["lvl"] < y["lvl"] or (x["lvl"] == y["lvl"] and x["pk"] < y["pk"]) else (c2, y)
                    if lose[1] in lose[0]["tx"]:
                        lose[0]["tx"].remove(lose[1])
    # AIS channels: bursts from many ships, not single transmissions; described as a band, not listed
    for c in chans:
        if c["info"]["kind"] == "ais":
            c["pileup_s"] = round(sum(x["d"] for x in c["tx"]), 1)
            c["tx"] = []

    # ---- off-raster and wideband activity
    offr = []
    for i, f in enumerate(fr):
        if spur[i]:
            continue
        d = min(abs(f - (161.500 + 0.025 * j)) for j in range(22)) * 1e3
        if PLAN == "ais" and d > TOL_KHZ and 161.4875 < f < LAND0 - 0.006:
            col = np.nan_to_num(rel[:, i], nan=-99)
            occ = float((col >= START_DB).mean() * 100)
            if occ >= 5:
                offr.append(dict(f=round(float(f), 4), occ=round(occ, 1)))
    with np.errstate(all="ignore"):
        wide_frac = np.nanmean(rel >= START_DB, 1)
    ws, we = runs(np.nan_to_num(wide_frac) > 0.4)
    wide = [dict(a=round(float(t[a]), 2), d=round(float(t[b - 1] - t[a] + 1 / sps), 2)) for a, b in zip(ws, we)]

    # ---- classify the transmissions
    events = []
    for c in chans:
        k = c["info"]["kind"]
        for x in c["tx"]:
            mid = x["a"] + x["d"] / 2
            w = where(mid)
            long_ = x["d"] > LONG_S
            if k == "off":
                cls = "unknown"
                what = ("Signal between the 25 kHz marine channels, where no marine station should be: "
                        "unknown / undefined (an off-frequency or 12.5 kHz-channel transmitter, or spill from a "
                        "strong neighbour).")
            elif k == "coast":
                cls = "coast_long" if long_ else "coast"
                if long_:
                    what = ("Long or continuous carrier on a marine coast-station channel: a coast station keyed "
                            "for minutes (e.g. a broadcast or a duplex link left open), or several coast stations "
                            "on the same channel heard together. A carrier that never stops could also be a steady tone from "
                            "interference or the receiver itself.")
                else:
                    what = ("Push-to-talk length transmission from a marine VHF coast station (port operations, "
                            "vessel traffic service or a ship-to-shore call), most likely voice.")
                if c["info"].get("asm"):
                    what += " (Could also be ASM digital data on this channel.)"
            elif k == "ship":
                cls = "ship_long" if long_ else "ship"
                chn = c["info"]["ch"]
                if chn == "70":
                    what = ("Activity on ch 70, the digital selective calling (DSC) channel: digital call or distress "
                            "alert bursts, not voice. Several ships' bursts close together can merge into one.")
                elif long_:
                    what = ("Long or continuous carrier on a marine ship-side or simplex channel: several ships on the "
                            "same channel heard together across the ISS's view, a station keyed for minutes, or a steady "
                            "tone from interference.")
                else:
                    what = ("Push-to-talk length transmission on a marine ship-side or simplex channel: a ship (or a coast "
                            "station on a simplex channel) calling or answering, most likely voice.")
                if chn == "16":
                    what += " Ch 16 is the distress, safety and calling channel, so most calls start here."
            elif k == "ham":
                cls = "ham_long" if long_ else "ham"
                what = (("Long or continuous carrier in the 2 m amateur band: a repeater or beacon, the ISS's own "
                         "amateur station if on 145.800/145.825 MHz, or interference.") if long_ else
                        ("Push-to-talk length transmission in the 2 m amateur band (" + c["info"]["service"].split(": ", 1)[1].split(".")[0]
                         + "): a radio amateur's FM voice or a packet burst."))
                if HAM_R1 and abs(c["fc"] - 144.800) < 0.001:
                    what += (" 144.800 MHz is the European APRS packet channel: short position and message packets from many "
                             "stations across the ISS's view merge together.")
                if not HAM_R1 and 144.375 <= c["fc"] <= 144.405:
                    what += (" 144.390 MHz is the North American APRS packet channel: short position and message packets "
                             "from many stations across the ISS's view merge into a near-continuous signal.")
            else:
                cls = "land_long" if long_ else "land"
                what = ("Long or continuous carrier on a land mobile frequency: a repeater, a data link or a "
                        "busy shared channel; one that never stops could also be a steady tone from interference or the "
                        "receiver itself.") if long_ else (
                        "Push-to-talk length transmission on a land mobile frequency (business, utility, "
                        "transport or public-safety radio), not maritime.")
            if k == "land" and NOAA[0] <= c["fc"] <= NOAA[1]:
                what += (" 162.400-162.550 MHz is also NOAA Weather Radio, a continuous weather broadcast, where the "
                         "ISS is within range of the US or its territories.")
            for kr, k0, k1, ka, kb, ktext in KNOWN:
                ta = (dt.datetime.strptime(dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime("%Y-%m-%d ") + ka, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp() - t0)
                tb = ta + (dt.datetime.strptime(kb, "%H:%M:%S") - dt.datetime.strptime(ka, "%H:%M:%S")).total_seconds()
                if kr == rid and k0 <= c["fc"] <= k1 and x["a"] < tb and x["a"] + x["d"] > ta:
                    cls, what = "unknown", ktext
            events.append(dict(cls=cls, fc=c["fc"], ch=c["info"]["ch"], name=c["info"]["name"], what=what,
                               where=w, utc=utc(t0, x["a"]), **x))
    for x in wide:
        events.append(dict(cls="unknown", fc=None, ch="", name="Whole band", lvl=None, pk=None, w=None,
                           what="Wideband event: much of the band rose at once (strong nearby interference "
                                "or the receiver overloading); undefined.", where=where(x["a"]),
                           utc=utc(t0, x["a"]), **x))
    events.sort(key=lambda e: e["a"])
    for i, e in enumerate(events):
        e["id"] = i + 1

    # ---- bands for the strip above the waterfall
    def b(a, z, kind, label, text):
        return dict(f0=a, f1=z, kind=kind, label=label, text=text)
    bands = [b(161.4875, 161.9625, "coast", "Marine VHF coast stations (ch 18-27, 78-86)",
               "Shore side of the duplex marine channels: coast radio stations, port operations and vessel "
               "traffic services talking to ships (the ships answer 4.6 MHz lower, outside this survey)."),
             b(161.9625, 161.9875, "ais", "AIS 1", "AIS channel A (161.975 MHz, ch 87B): automatic ship position reports."),
             b(161.9875, 162.0125, "coast", "Ch 28", "Marine ch 28 coast side / ASM 2 data channel; the receiver also has a spur here."),
             b(162.0125, 162.0375, "ais", "AIS 2", "AIS channel B (162.025 MHz, ch 88B): automatic ship position reports."),
             b(162.0375, 162.5125, "land", "Land mobile radio (not maritime)",
               "Above the marine band: land mobile radio (business, utility, transport, public-safety radio). "
               "In the US and its territories 162.400-162.550 MHz is NOAA Weather Radio. This survey was over "
               + (R.get("area") or R["label"]) + ".")]
    if PLAN == "marine":
        bands = [b(156.0, 157.4375, "ship", "Marine VHF ship side and simplex (ch 01-28, 60-88)",
                   "What ships transmit on: the ship side of the duplex channels and the simplex channels, including "
                   "ch 16 (156.800 MHz, distress, safety and calling) and ch 70 (156.525 MHz, digital selective calling)."),
                 b(157.4375, 160.6125, "land", "Land mobile radio (not maritime)",
                   "Between the marine ship and coast blocks: land mobile radio (business, utility, transport, public-safety radio)."),
                 b(160.6125, 160.9625, "coast", "Coast stations (ch 01-05, 07, 60-66)",
                   "Shore side of the lower duplex marine channels: coast stations answering ships 4.6 MHz lower."),
                 b(160.9625, 161.4875, "land", "Not a marine duplex block",
                   "Its ship-side twins are simplex channels, so coast stations do not use it: land mobile or other use.")] + bands[:-1] + [
                 b(162.0375, 162.5125, "land", "Land mobile radio (not maritime)", bands[-1]["text"])]
        bands[4]["label"] = "Coast stations (ch 18-27, 78-86)"
    if PLAN == "ais" and fr[0] < 161.4:
        bands.insert(0, b(160.9625, 161.4875, "land", "Not a marine duplex block",
                          "Its ship-side twins are simplex channels, so coast stations do not use it: land mobile or other use."))
    if PLAN == "ais" and fr[-1] > 162.6:
        bands[-1]["f1"] = 163.0125
    if PLAN == "pmr":
        bands = [b(a, z, "land", t if z - a > 0.1 else "", t + ". Allocation: European Common Allocation table (ERC Report 25); "
                   "this survey was over " + (R.get("area") or R["label"]) + ".") for a, z, t in PMR_PLAN]
    elif PLAN == "ham" and HAM_R1:
        bands = [b(a, z, "ham", t.split(";")[0].split(":")[0], "2 m amateur band (IARU Region 1 band plan): " + t + ".") for a, z, t in HAM_EU]
    elif PLAN == "ham":
        bands = [b(a, z, "ham", t.split(";")[0].split(":")[0], "2 m amateur band (North American band plan, ARRL): " + t + ".") for a, z, t in HAM_PLAN]
    bands = [x for x in bands if x["f1"] > fr[0] and x["f0"] < fr[-1]]

    counts = {}
    for e in events:
        counts[e["cls"]] = counts.get(e["cls"], 0) + 1
    busiest = sorted([c for c in chans if c["info"]["kind"] != "ais"], key=lambda c: -c["duty"])[:5]
    summ = dict(id=rid, label=R.get("area") or R["label"], t0=t0, seconds=nsec, spectra=int(len(t)),
                f0=float(fr[0]), f1=float(fr[-1]), bin_khz=bw / 1e3, counts=counts,
                ais_short={c["info"]["ch"]: c["short"] for c in chans if c["info"]["kind"] == "ais"},
                ais_duty={c["info"]["ch"]: c["duty"] for c in chans if c["info"]["kind"] == "ais"},
                coast_on=sum(1 for c in chans if c["info"]["kind"] == "coast" and c["tx"]),
                coast_n=sum(1 for c in chans if c["info"]["kind"] == "coast"),
                land_on=sum(1 for c in chans if c["info"]["kind"] == "land" and c["tx"]),
                land_n=sum(1 for c in chans if c["info"]["kind"] == "land"),
                longest=max(events, key=lambda e: e["d"]) if events else None,
                busiest=[dict(name=c["info"]["name"], fc=c["fc"], duty=c["duty"]) for c in busiest],
                off_raster=offr, wide=len(wide), steady_tones_mhz=tone_mhz, page=f"survey_{rid}.html", track=track)
    n_all = len(events)
    n_coast = counts.get("coast", 0) + counts.get("coast_long", 0)
    n_land = counts.get("land", 0) + counts.get("land_long", 0)
    n_long = counts.get("coast_long", 0) + counts.get("land_long", 0)
    med = float(np.median([e["d"] for e in events])) if events else 0
    bz = sorted([c for c in chans if c["info"]["kind"] == "coast" and c["tx"]], key=lambda c: -c["duty"])[:3]
    top = ", ".join(f"{c['info']['name'].replace('Marine ', '')} ({c['duty']:.0f}%)" for c in bz)
    ais = summ["ais_duty"]
    a1, a2 = ais.get("87B", 0), ais.get("88B", 0)
    mins = f"{nsec // 60} min {nsec % 60} s"
    fx = R.get("story_facts") or {}
    tA, tB = bool(fx.get("a_tone")), bool(fx.get("b_tone"))
    for c in chans:
        if c["info"]["kind"] == "ais":
            c["info"]["tone"] = tA if c["info"]["ch"] == "87B" else tB
    if tA or tB:
        which = "both AIS channels" if tA and tB else ("AIS channel A" if tA else "AIS channel B")
        ais_txt = (f"A narrow steady tone sat on {which} (interference or a receiver artefact). Where it could be "
                   f"told apart it is left out, but it can hide weak AIS bursts and may still raise the busy figures "
                   f"here ({a1:.0f}% and {a2:.0f}%); the story's figures, measured away from the tone, are "
                   f"{fx.get('a_up', 0):.0f}% and {fx.get('b_up', 0):.0f}%.")
        ais_st = ("partly hidden by a steady tone on both (interference or a receiver artefact)" if tA and tB else
                  f"partly hidden: a steady tone sat on {'channel A' if tA else 'channel B'} (interference or a "
                  f"receiver artefact)")
    elif min(a1, a2) >= 80:
        ais_txt = (f"Both AIS channels were up almost all the time ({a1:.0f}% and {a2:.0f}%): bursts from many ships "
                   f"piling up.")
        ais_st = "crowded with bursts from many ships"
    elif max(a1, a2) >= 30:
        ais_txt = (f"The AIS channels were busy {a1:.0f}% and {a2:.0f}% of the time: often several ships at once.")
        ais_st = "often busy with several ships at once"
    else:
        ais_txt = (f"The AIS channels were busy only {a1:.0f}% and {a2:.0f}% of the time: few ships in view, so most "
                   f"bursts stood alone.")
        ais_st = "mostly quiet: few ships in view"
    unk = counts.get("unknown", 0)
    n_used = summ["coast_on"]
    if summ['coast_n'] == 1:   # narrow 0.1 MHz recordings: only one coast-station channel lies far enough inside the band
        coast_txt = (f"{n_coast} {'was' if n_coast == 1 else 'were'} on a marine VHF coast-station channel (only one could be measured in this narrow band"
                     + (f": {top.replace(' (', ', busy ').rstrip(')')} of the time)" if n_coast and top else ", and it was not used)"))
    else:
        coast_txt = (f"{n_coast} {'was' if n_coast == 1 else 'were'} on marine VHF coast-station channels ({n_used} of the {summ['coast_n']} in the "
                     f"band that could be measured {'was' if n_used == 1 else 'were'} used{('; the busiest ' + ('was ' if top.count('(') == 1 else 'were ') + top) if n_coast else ''})")
    bp = float(blank.mean() * 100)
    blank_txt = (f" {bp:.0f}% of the spectra were blank (no receiver output), so this covers only the rest." if bp >= 5 else "")
    tm = summ.get("steady_tones_mhz") or []
    if tm:
        blank_txt += (f" {len(tm)} steady narrow tone{'s' if len(tm) > 1 else ''} (at "
                      f"{', '.join(f'{x:.4f}' for x in tm[:6])}{' …' if len(tm) > 6 else ''} MHz), on all the time "
                      f"wherever the ISS was, {'were' if len(tm) > 1 else 'was'} left out as interference or receiver "
                      f"spurs.")
    if summ["f1"] - summ["f0"] < 0.2:
        blank_txt += (" This recording covers only 0.1 MHz around the two AIS channels: just the edges of marine "
                      "channels 27 and 28 and of the first land mobile channel are in it (and ch 28 sits under the "
                      "receiver's centre tone), so those figures are less certain than in the 1 MHz recordings.")
    dur_txt = (f" Half the transmissions lasted under {med:.1f} s (push-to-talk length); {n_long} lasted more than a "
               f"minute." if n_all else "")
    summ["lede"] = (
        (f"<b>In {mins} the receiver picked out {n_all:,} transmission{'s' if n_all != 1 else ''} of a second or more.</b> "
         f"{coast_txt}, {n_land} on land mobile frequencies above 162.05 MHz (not maritime) and {unk} unknown "
         f"(between channels, or identified separately). " if n_all else
         f"<b>In {mins} the receiver picked out no transmissions of a second or more</b> (no voice or radio traffic "
         f"on the channels in the band). ")
        + f"{ais_txt}{dur_txt}{blank_txt}")
    summ["story"] = (
        f"Detailed analysis: the two AIS channels were {ais_st}. "
        + (f"{n_coast} transmissions were on marine VHF "
           f"coast-station channels 18–28 and 78–88 (coast radio stations, port operations and vessel traffic services "
           f"talking to ships, most likely voice), {n_land} on land mobile radio above 162.05 MHz (business, utility, "
           f"transport and public-safety radio, not maritime) and {unk} unknown." if n_all else
           "No voice or other radio transmissions of a second or more were found on the channels in the band.") + blank_txt
        + (f" {n_long} long carrier{'' if n_long == 1 else 's'} lasted over a minute: a station keyed for minutes, or several stations sharing "
           f"one channel across the ISS's 4,500 km wide view." if n_long else ""))
    if PLAN == "ais" and fr[0] < 161.4:
        for k in ("lede", "story"):
            summ[k] = summ[k].replace("above 162.05 MHz", "above 162.05 or below 161.49 MHz")
    if PLAN != "ais":      # the wide marine recording and the 2 m amateur band recording: their own summary
        kinds = (("ship", "on marine ship-side or simplex channels (ships, most likely voice)"),
                 ("coast", "on marine coast-station channels"), ("land", "on land mobile frequencies (not maritime)"),
                 ("ham", "in the 2 m amateur band"), ("unknown", "unknown"))
        nk = {k: counts.get(k, 0) + counts.get(k + "_long", 0) for k, _ in kinds}
        parts = [f"{nk[k]:,} {t}" for k, t in kinds if nk[k]]
        bz = sorted([c for c in chans if c["info"]["kind"] in (("land",) if PLAN == "pmr" else ("ship", "coast", "ham")) and c["tx"]], key=lambda c: -len(c["tx"]))[:4]
        topn = ", ".join(f"{c['info']['name'].replace('Marine ', '')} ({len(c['tx'])})" for c in bz)
        n_long = sum(counts.get(k + "_long", 0) for k, _ in kinds)
        ch16 = next((c for c in chans if c["info"].get("ch") == "16" and c["info"]["kind"] == "ship"), None)
        ch70 = next((c for c in chans if c["info"].get("ch") == "70" and c["info"]["kind"] == "ship"), None)
        extra = ""
        if ch16:
            extra += f" Ch 16 (distress, safety and calling) was up {ch16['duty']:.0f}% of the time with {len(ch16['tx'])} transmissions of a second or more."
        if ch70:
            extra += f" Ch 70 (DSC) had {ch70['short']} short bursts."
        if PLAN == "marine":
            extra += f" {ais_txt}"
            extra += (f" The bins are {bw / 1e3:.1f} kHz wide, about a third of a 25 kHz channel, so neighbouring channels "
                      f"can spill into each other and the channel figures are approximate.")
        elif PLAN == "pmr":
            extra += (" The folder name says this test was aimed at animal-tracking tags. Such tags send short, weak pulses, and only "
                      "signals of a second or more are listed here, so this can't show whether any were heard.")
            if "163-165" in R["label"]:
                extra += " The folder name also says 163-165 MHz, but the captures were made at 150-155 MHz."
            extra += " The recording has no AIS channels."
        else:
            iss = [c for c in chans if abs(c["fc"] - 145.825) < 0.001 or abs(c["fc"] - 145.800) < 0.004 or abs(c["fc"] - 145.820) < 0.004 or abs(c["fc"] - 145.830) < 0.004]
            if iss:
                up = max(c["duty"] for c in iss)
                extra += (f" Around 145.800/145.825 MHz, where the ISS's own amateur station transmits a few metres from "
                          f"this receiver, the band was up {up:.0f}% of the time"
                          + (": the station itself was probably on." if up >= 30 else "."))
            extra += " The recording has no AIS channels."
        summ["lede"] = ((f"<b>In {mins} the receiver picked out {n_all:,} transmission{'s' if n_all != 1 else ''} of a second or more:</b> "
                         + ", ".join(parts) + "." + (f" Most active: {topn}." if topn else "") if n_all else
                         f"<b>In {mins} the receiver picked out no transmissions of a second or more.</b>")
                        + (f" Half lasted under {med:.1f} s (push-to-talk length); {n_long} lasted more than a minute." if n_all else "")
                        + extra + blank_txt)
        summ["story"] = ("Detailed analysis: " + (f"{n_all:,} transmissions: " + ", ".join(parts) + "." if n_all else
                         "no transmissions of a second or more.") + extra + blank_txt)
    summ["plan"] = PLAN
    if PLAN == "pmr":
        summ["plan_note"] = ("Frequencies are matched to the European Common Allocation table (ERC Report 25): 150.05-155 MHz is land mobile radio "
            "(business, public-safety, transport and military users), 150.05-153 MHz is shared with radio astronomy, and in 153-154 MHz the base "
            "stations transmit. Channels are taken on a 12.5 kHz raster. 151.775, 151.825 and 151.875 MHz are also Russian railway "
            "train-radio channels. National use differs, and the plan was not checked for Kazakhstan. There are no marine or AIS channels in this recording.")
    elif PLAN == "ham" and HAM_R1:
        summ["plan_note"] = ("Frequencies are matched to the IARU Region 1 (Europe) 2 m amateur band plan, on a 12.5 kHz raster: satellite downlinks, "
            "CW, SSB, beacons, data and packet (144.800 MHz is APRS in Europe), FM repeater inputs, FM simplex, FM repeater outputs and satellites. "
            "The ISS's own amateur radio station (ARISS) transmits voice on 145.800 MHz and APRS packet on 145.825 MHz from a few metres away, "
            "so it can swamp that part of the band. There are no AIS channels in this recording.")
    summ["centre_mhz"] = round(float(centre), 3)
    summ["median_s"] = round(med, 2)
    data = dict(summary=summ, bands=bands, channels=[dict(duty=c["duty"], short=c["short"],
                lvl=c["lvl"], n=len(c["tx"]), pileup_s=c.get("pileup_s"), **c["info"]) for c in chans], events=events,
                img=dict(src=f"data/surveys/{rid}_analysis.png", w=nb, h=nrow, rows_per_s=ROWS,
                         f0=float(fr[0]), bin_mhz=bw / 1e6, lo=LO, hi=HI),
                title=f"{R['label']} · {utc(t0, 0)[:5]}–{utc(t0, nsec)[:5]} UTC, "
                      f"{dt.datetime.fromtimestamp(t0, dt.timezone.utc):%d %b %Y}")
    with open(os.path.join(out, "viewer", "data", "surveys", f"{rid}_analysis.js"), "w", encoding="utf-8") as fh:
        fh.write("window.ANALYSIS=" + json.dumps(data, separators=(",", ":")) + ";\n")
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "survey_analysis_template.html"),
               encoding="utf-8").read()
    with open(os.path.join(out, "viewer", f"survey_{rid}.html"), "w", encoding="utf-8") as fh:
        fh.write(tpl.replace("__ID__", rid).replace("__STAMP__", os.environ.get("SITE_STAMP", "1")))
    json.dump(summ, open(os.path.join(out, "surveys", f"analysis_{rid}.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps({k: summ[k] for k in ("counts", "ais_short", "ais_duty", "coast_on", "coast_n", "land_on",
                                           "land_n", "wide")}))
    print(summ["lede"])
    print("longest", summ["longest"])
    print("track", [(x["s"], x["over"]) for x in track])
    print("png", os.path.getsize(png), img.shape)


if __name__ == "__main__":
    idx = open(os.path.join(sys.argv[2], "viewer", "data", "surveys", "index.js"), encoding="utf-8").read()
    listed = {r["id"] for r in json.loads(idx[idx.index("["): idx.rindex("]") + 1])}
    for rid in (sys.argv[3:] or ["s06"]):
        if rid not in listed:      # shorter than a minute or mostly blank: not in the viewer's survey list, so no page
            print(f"skipped {rid}: not in the viewer's survey list")
            continue
        main(sys.argv[1], sys.argv[2], rid)
