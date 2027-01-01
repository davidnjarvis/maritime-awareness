# Build scripts

The programs that made the files in `data/` and `lib/`. The site itself needs none of them: it is static.
Python 3.13 with `numpy`, plus what each script names (`pandas shapely pyshp pillow cdflib matplotlib mapbox_vector_tile openpyxl`);
`sea_routes/` is Rust. `<repo>` is this repository, `<OUT>` a work folder.

**The site cannot be built from scratch out of this repository.** The first steps read files that are not here (see below), and
the programs for some of them are lost. Everything after the ship tracks can be.

## Can be run from this repository and public downloads

| Script | Makes | Checked in December 2026 |
|---|---|---|
| `viewer_data.py` | reads the site's ship data as arrays; `--ais-data <OUT>` writes the input of `build_insights.py` | read back identical |
| `build_time_slices.py` | `data/s`, `k`, `t`, `tracks`, `names`, `manifest.json`, from the older layout (commit `c42d54a`) or from the present files | identical |
| `build_fix_tiles.py` | `data/g`, the positions by place for the geofence search | made new; results in the viewer checked against a separate calculation for 7 shapes, all identical |
| `build_density.py` | `data/d`, the traffic density grids | made new |
| `build_fish.py` | `data/fish`, where fish species live, from the AquaMaps database (1.2 GB download, address at the top of the script) | made new; each species' name checked against its ID in the database |
| `build_iss_track.py` | the ISS track in `data/s`, from NASA's own records; `build_surveys.py --positions` then puts it into `data/surveys` | made new. Within 3 km of NASA's trajectory data near their page dates, bar one the page itself had wrong; no jumps |
| `build_shipping_lanes.py` * | `data/shipping_lanes.js` | identical to the published file |
| `build_eez.py` * | `data/eez.js` | 281 of 285 outlines identical, four differ by up to 0.07 % of their area; all else identical |
| `build_watchlists.py` * | `data/watchlist.js` | all 442 OFAC matches identical. Dark gaps: 7,382 against 7,668 published (see note) |
| `build_vessel_filters.py` * | `data/vessel_meta.js` | identical, but from a ship-type list taken out of the published file |
| `flag_outliers.py` * | a list of impossible positions | finds 300 of 300 planted errors, no false ones among the rest |
| `build_insights.py` | `data/insights.js` | runs; 7,382 dark gaps against 7,668 (see note), 57 of the 60 listed ones the same |
| `sea_routes/` | predicted routes: `export.py`, then `landroute check` / `solve` | export identical; the solver was not run again |
| `build_geo.py`, `fetch_waterways.py`, `build_inland.py` | `data/geo/` from OpenStreetMap, OpenFreeMap and Natural Earth | not run again |
| `build_earth_textures.py` | `lib/earth_*.jpg` and the `_2k` copies, from NASA GIBS pictures | not run again |

\* The first version was lost. It was written again from its description, its output and the notes in `key.html`.

**Note on dark gaps.** The published findings were made from tracks with up to one position per ship every 10 minutes. The site
holds one every 20 minutes, so a few hundred ships miss the "at least 3 fixes before and after" rule. The published files were
therefore left as they are. Run again, `build_watchlists.py` and `build_insights.py` would replace them with slightly shorter lists.

## Need files that are not in this repository

| Script | Makes | Missing input |
|---|---|---|
| `build_surveys.py`, `add_recordings.py`, `build_survey_analysis.py`, `build_survey_stories.py` | `data/surveys/`, `survey_*.html` | the original spectrum captures (`.ais` files), `surveys/recordings.json` |

## Lost, and not written again

| Script | Made | Why not |
|---|---|---|
| the raw AIS decoder and cleaner (name unknown) | the ship tracks and `data/datalog_unid.js` | needs the raw AIVDM files, the original Processed output and the GLASS Data Log. The cleaning rules are only partly described, so a new version could not be checked. |
| `build_report_page.py` | `report.html` and the PDF | its source text is gone. **Edit `report.html` directly**; the PDF must then be made again by hand. |
| `build_profile_page.py` | `profile.html` | its source, `profile_david_jarvis.md`, is gone. **Edit `profile.html` directly.** |
| `build_pulse_image.py` | the picture of the keyed pulses in the 7 December 2016 story | needs the original capture. |

`build_watchlists.py` leaves out two sources the viewer has a place for, because the published file never held them: the Combined IUU
Fishing Vessel List (a form asks who is downloading) and the NGA piracy reports (the service was down).
Nothing here may call a ship sanctioned because of its name alone: see the notes at the top of that script.
