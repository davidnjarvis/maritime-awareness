# GLASS AIS – vessel movements on a globe

Interactive globe of space-based AIS ship reports (Sep 2016 – Jun 2017) received by the GLASS
Maritime Awareness Payload, with the ISS ground track and its AIS radio horizon.

* Play / pause, speed control, clickable timeline, UTC time code
* Drag to rotate, scroll / pinch / double-click to zoom, Globe or Flat map
* Ships glide between satellite fixes; hover or tap for vessel details, click for the full track
* Data: CRC-validated, de-duplicated, GPS-to-UTC corrected AIVDM; Nov 22 – Dec 31 2016 comes from the
  original processed output (no raw signal files survive for those days) and is marked as such
* Ship positions are thinned to at most one fix per vessel per 20 minutes to keep the download small
* GLASS spectrum-survey playback: pick a recording to jump to its ISS pass at real-time speed, with a ribbon
  along the ISS ground track colored by AIS channel level each second and a scrolling waterfall
  (`data/surveys/`: a small index, plus one file per recording loaded only when it is picked); the waterfall
  pops out (⧉) into a window you can drag and resize, full screen on phones, with a sharper waterfall
  (`<id>_hi.js`, loaded only when popped out), and *Exit survey* restores normal playback
* Outlier fixes (outside the ISS's AIS footprint, or > 60 kn to and from both neighbors) were removed before
  publishing; trails show only the movement within the chosen trail time
* *Shipping lanes* menu (☰ on phones): major, middle and minor lanes (Benden 2022, from the CIA Map of the
  World's Oceans) with a show/hide toggle, and a list of chokepoints to fly to (`data/shipping_lanes.js`,
  loaded when switched on)
* *Insights* panel: dark ships, signal clashes and busiest lanes, each with a note on how it was worked out;
  clicking a finding flies the globe to that place and time (`data/insights.js`, loaded when first opened)
* *Vessel type* menu: ▸ on each type opens its detailed AIS types and its flag countries (from the MMSI's
  ITU country code), each with checkboxes, so e.g. only Chinese-flagged fishing vessels can be shown
  (`data/vessel_meta.js`, loaded when first needed)
* *Geofence search* panel (☰ on phones): draw shapes on the globe or flat map and list the ships that reported a position
  inside, filtered by type (with a Government group), flag, time, name, speed and length of stay; shapes are kept in the
  browser, and a link carries one or all of them with their filters (`lib/geofence.js`, `data/g/`, loaded on first use, and
  only the squares a shape touches)
* *Traffic density* panel (☰ on phones): a heat map per ship type over the whole data set, with fishing split into active,
  not making way and making way (`lib/density.js`, `data/d/`, one small file per type, loaded when checked)
* *Fish populations* panel (☰ on phones): where 21 common species (halibut, salmon, tunas, cod and more) are likely to live,
  from AquaMaps; pick one or several (`lib/fish.js`, `data/fish/`, one small file per species, loaded when switched on)
* *Story* button: a narrated tour in four chapters (the data, finds, problems, uses) that flies the globe from stop to stop,
  with Back, Next and Exit (`lib/guide.js`, text in `lib/story.js`)
* *Getting started* button: walks through each control, frames it and shows what it does (`lib/guide.js`). Neither opens by
  itself, both load only when pressed, and on Exit the viewer goes back to how it was
* *EEZ boundaries* menu (☰ on phones): one switch for all exclusive economic zones, a switch per country (with
  search, all/none and "only"), and *Highlight ships inside the EEZs shown*, which grays out the ships outside
  them and makes the legend count only the ships inside (`data/eez.js`, loaded when first used)
* *Watchlist* panel (☰ on phones): pick an EEZ and check categories (sanctioned: US Treasury OFAC SDN vessel
  entries; IUU fishing: Combined IUU Fishing Vessel List, once downloaded by hand; piracy reports: NGA ASAM;
  dark: the viewer's own AIS-gap rule) to list and ring every matching ship that was in or crossed that zone,
  with how each match was made (IMO, MMSI, name). A ship that only shares a name with a listed vessel is never called
  sanctioned: it is tagged "Same name only" and not counted. The ship data covers only Sept 2016 - June 2017, while GLASS
  was operating; the lists are today's (`data/watchlist.js`, loaded when first opened; scripts/build_watchlists.py)
* Spectrum survey stories open in a side panel that can be dragged anywhere by its title and resized from its
  corner (double-click the title to put it back; full screen on phones); the 7 Dec 2016 story shows the
  keyed pulses' waterfall, and the surveys analyzed so far link to a detailed analysis page (`survey_<id>.html`)
  where every band, channel and transmission can be hovered or clicked to see what it likely is (all 25 recordings in the list;
  the 156-162.5 MHz, 150-155 MHz and 2 m amateur band recordings use their own band plans)
* *Map details* panel (☰ on phones): coastlines, islands, lakes and borders sharpen as you zoom in (three levels of
  coastline, down to about 40 m, loaded only for the area on screen); nautical charts appear when zoomed in close to
  a coast (OpenSeaMap sea marks worldwide, NOAA charts in US waters); separate toggles for state, province and
  territory outlines and for major cities. Works on the globe, the flat map, the map and satellite surfaces, and in clips
* Layout on a computer: every dropdown panel in the right-hand column (*Vessel type*, *GLASS Data Log*,
  *Spectrum surveys*, *Map details*, *Shipping lanes*, *EEZ boundaries*, *Watchlist*; one open at a time, the closed ones as slim
  title rows); *Find ship* top left with the Satellite/Map, Insights and zoom buttons under it; the survey waterfall
  and the ship card sit just left of the right-hand column
* *About the payload* (`about.html`, with ESA's photo of the COLAIS antenna, a photo of the front panel and NASA's photo of the installed hardware, all in `img/`) and *Key*
  (`key.html`, with a small drawn sample of each symbol, line style and color) pages, linked from the header
  (? on phones)
* *Survey report* (`report.html`, with a PDF copy): the spectrum survey after-action report, linked from the
  header next to *About the payload* (? on phones) and from the About and Key pages
* *About David Jarvis* (`profile.html`, edited directly): his work on
  GLASS, linked from the header after *Key* (? on phones)
* A first visit downloads about 1.3 MB on a phone and 2.5 MB on a computer. The ship data is cut into 65 stretches of time
  (`data/s/`), loaded as playback reaches them; snapshots (`data/k/`) make jumps along the timeline quick; whole tracks
  (`data/t/`) and names (`data/names.bin.gz`) load when a ship is picked, pointed at or searched for. If a file does not load, the
  viewer says so in a small note, keeps going with the rest and tries again
* Works from the keyboard: Tab to the timeline, then ←/→ one hour (Shift: one day), Page Up/Down one week, Home/End;
  Space plays and pauses unless a button has the focus
* Data files are loaded with a build stamp (`?v=...`), so a browser never mixes a new page with old cached data
* GLASS Data Log: its checked ship positions are merged into the tracks where the AIVDM files have no fix
  for that ship and second (the info panel names the source and virtual radio); positions with no ship ID
  can be shown as small squares colored by virtual radio (`data/datalog_unid.js`, loaded only when that
  toggle is switched on), and a virtual-radio (VR 0-7) filter applies to both

The site is fully static (no build step, no server code). The programs that made the data are in
[`scripts/`](scripts/README.md), with a list of what can and cannot be made again from this repository. Total size is about the sum of `data/` + `lib/`.

## Publish on GitHub Pages

1. On github.com create a new **public** repository (e.g. `maritime-awareness`), without a README.
2. From this folder (the one containing `index.html`):

   ```
   git init
   git add .
   git commit -m "AIS globe viewer"
   git branch -M main
   git remote add origin https://github.com/<your-user>/maritime-awareness.git
   git push -u origin main
   ```

   (The browser "upload files" page also works: every file here is well under its 25 MB limit.
   Drag in the *contents* of this folder, including the `data` and `lib` folders.)
3. In the repository: **Settings → Pages → Build and deployment → Source: Deploy from a branch**,
   Branch **main**, folder **/ (root)**, Save.
4. After a minute or two the site is live at `https://<your-user>.github.io/maritime-awareness/`.

## Try it locally first

The page fetches its data, so it must be served over http (double-clicking `index.html` will not work):

```
python -m http.server 8000
```

then open <http://localhost:8000/>.

## License

The code is under the [MIT license](LICENSE). The data, images, map tiles and texts are **not**: each has its own terms, listed in
[DATA-LICENSES.md](DATA-LICENSES.md). In short: the coastline and predicted routes are ODbL (© OpenStreetMap contributors), the EEZ
boundaries CC BY 4.0 (Flanders Marine Institute), the fish maps non-commercial only (AquaMaps, CC BY-NC 3.0), the satellite view non-commercial only (EOX, CC BY-NC-SA 4.0), and no
license is given for the GLASS ship and spectrum data.

## Credits

For readers of the site: [credits.html](credits.html), also shown inside the viewer (*All credits*, bottom right).

Earth surface (default): NASA Blue Marble and Black Marble via NASA Global Imagery Browse Services (GIBS), lit for the time being played; optional clouds of the day from NASA GIBS (VIIRS Corrected Reflectance, Suomi NPP); look and shader colors adapted from earth-moon-solar, © 2026 Ethan Rogers, MIT (https://github.com/ethanplusai/earth-moon-solar). world view Natural Earth via world-atlas; closer in, coastlines © OpenStreetMap contributors (ODbL 1.0, https://www.openstreetmap.org/copyright), simplified, with inland waters via OpenFreeMap / OpenMapTiles, and borders, lakes, state/province outlines and cities from Natural Earth 1:10m (public domain); files in `data/geo/`, drawn by `lib/geomap.js`. Nautical charts (when zoomed in, not for navigation): sea marks worldwide © OpenSeaMap (tiles CC BY-SA 2.0, data ODbL); charts of US waters from the NOAA Office of Coast Survey Chart Display Service. Satellite view (loaded only when selected): EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2024), CC BY-NC-SA 4.0 (non-commercial use), tiles via EOX::Maps (https://maps.eox.at); backdrop NASA Blue Marble Next Generation (Reto Stöckli, NASA Earth Observatory; public domain). Libraries: d3, topojson-client (ISC, see `lib/LICENSES.txt`).
ISS position: NASA Johnson Space Center, Space Radiation Analysis Group (E. Semones), data set ISS_DOSANL_TEPC, https://doi.org/10.48322/0ba1-1764, from NASA's Space Physics Data Facility (public domain, CC0), with state vectors from NASA Human Space Flight's trajectory pages (US government work, copies kept by the Internet Archive); corrected and smoothed by `scripts/build_iss_track.py`.
Ship and spectrum data: received by the GLASS payload on the ISS, 2016–17; decoded, cleaned and published by David Jarvis. Flag countries: ITU, Table of Maritime Identification Digits. Watchlist: US Treasury OFAC SDN list (US government work). Photo of the hardware on the ISS: NASA, iss048e045369. Photo of the COLAIS antenna: ESA. Photo of the front panel: courtesy of David Jarvis.
Predicted stretches (sea routes, on by default; hide with the "Sea routes" toggle): routed on the site's own coastline (© OpenStreetMap contributors), with open-sea parts from searoute-py / Marnet network (Eurostat SeaRoute); estimates, not recorded data.
Shipping lanes: Benden, P. (2022), Global Shipping Lanes, https://doi.org/10.5281/zenodo.6361763 (its author names three different licenses, the strictest CC BY-NC 4.0; see DATA-LICENSES.md), from the CIA Map of the World's Oceans (2012). Chokepoints: U.S. EIA. Insights place names: Natural Earth (public domain).
Fish populations: Kaschner, K., Kesner-Reyes, K., Garilao, C., Segschneider, J., Rius-Barile, J., Rees, T., & Froese, R. (2019, October), AquaMaps: Predicted range maps for aquatic species, https://www.aquamaps.org (CC BY-NC 3.0, non-commercial).
EEZ boundaries: Flanders Marine Institute (2023), Maritime Boundaries Geodatabase: Exclusive Economic Zones (200NM), version 12, https://www.marineregions.org/, https://doi.org/10.14284/632 (CC BY 4.0); simplified for display; no legal value.

## Spectrum survey names

The viewer names each survey by the area under the ISS ground track during the recording. Original names:

Recordings more than 70% blank (no usable receiver output), shorter than a minute, or with no transmissions (the six 92-second tests) are not in the viewer, nor is the 6 Dec 2016 17:37 recording (68.7% blank); they are listed here.

| Start (UTC) | Name in the viewer | Band | Original name | Folder | In viewer |
|---|---|---|---|---|---|
| 2016-11-28 20:50:26 | Eastern Atlantic → Europe → Central Asia | 161.95–162.05 MHz | flight 1 | `2016-11-28\Spectrum Survey - 2016-11-28 (1) - Flight` | yes |
| 2016-11-28 22:26:48 | Eastern Atlantic → Europe → Caspian Sea | 161.95–162.05 MHz | flight 2 | `2016-11-28\Spectrum Survey - 2016-11-28 (2) - Flight` | yes |
| 2016-12-01 15:37:55 | Western North Pacific, near Wake Island | 161.5–162.5 MHz | test1 (161.5 MHz part) | `2016-12-01\Spectrum Survey - 2016-12-01 (test1)` | yes |
| 2016-12-01 15:38:32 | Western North Pacific, near Wake Island | 430.198–431.198 MHz | test1 (430.2 MHz part) | `2016-12-01\Spectrum Survey - 2016-12-01 (test1)` | no (1 s long) |
| 2016-12-01 15:42:34 | Central Pacific, Kiribati to Tuvalu | 161.5–162.5 MHz | test2 | `2016-12-01\Spectrum Survey - 2016-12-01 (test2)` | no (73.1% blank) |
| 2016-12-01 16:39:10 | North Africa → Mediterranean → Black Sea | 161.5–162.5 MHz | test3 | `2016-12-01\Spectrum Survey - 2016-12-01 (test3)` | yes |
| 2016-12-05 22:25:47 | Eastern Pacific → Mexico → North America | 161.95–162.05 MHz | 0.1MHz, E Pacific | `2016-12-05\Spectrum Survey - 2016-12-05 (0.1MHz, E Pacific)` | yes |
| 2016-12-05 22:48:54 | North Atlantic → Mediterranean → North Africa | 161.95–162.05 MHz | 0.1MHz, N Atlantic | `2016-12-05\Spectrum Survey - 2016-12-05 (0.1MHz, N Atlantic)` | yes |
| 2016-12-06 15:31:50 | North Africa → Europe → Central Asia | 161.95–162.05 MHz | 0.1MHz, N Africa & M… | `2016-12-06\Spectrum Survey - 2016-12-06 (0.1MHz, N Africa & M` | yes |
| 2016-12-06 15:59:46 | Taiwan → Western Pacific → Coral Sea | 161.95–162.05 MHz | 0.1MHz, E China Sea | `2016-12-06\Spectrum Survey - 2016-12-06 (0.1MHz,E China Sea)` | no (71.3% blank) |
| 2016-12-06 16:31:21 | South Pacific → Chile | 161.95–162.05 MHz | 0.1MHz, S Pacific | `2016-12-06\Spectrum Survey - 2016-12-06 (0.1MHz, S Pacific)` | no (97.9% blank) |
| 2016-12-06 17:37:05 | South China Sea → Indonesia → Australia | 161.95–162.05 MHz | 0.1MHz, S China Sea | `2016-12-06\Spectrum Survey - 2016-12-06 (0.1MHz, S China Sea)` | no (68.7% blank, left out as not useful to readers) |
| 2016-12-06 21:29:05 | Eastern South Pacific, east of the Marquesas | 161.95–162.05 MHz | EU test 1 | `Misc\EU Tests\EU Spectrum Survey Test - 1` | yes |
| 2016-12-07 15:26:44 | Oceania → South Pacific | 161.95–162.05 MHz | 0.1MHz, S Pacific… | `2016-12-07\Spectrum Survey - 2016-12-07 (0.1MHz, S Pacific &` | no (100.0% blank) |
| 2016-12-07 16:13:34 | Eastern Atlantic → Europe → Central Asia | 161.5–162.5 MHz | 1MHz, E Atlantic & E… | `2016-12-07\Spectrum Survey - 2016-12-07 (1MHz, E Atlantic & E` | yes |
| 2016-12-07 16:28:15 | Central Asia → South China Sea → Australia | 161.5–162.5 MHz | 1MHz, S China Sea | `2016-12-07\Spectrum Survey - 2016-12-07 (1MHz, S China Sea)` | yes |
| 2016-12-07 17:47:03 | North Atlantic, between Bermuda and the Azores | 161.5–162.5 MHz | FU test 2016-12-07 (1) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-07 (1)` | no (32 s long) |
| 2016-12-07 17:51:49 | Eastern Atlantic → Europe → Central Asia | 161.5–162.5 MHz | 1 MHz, N Atlantic… | `2016-12-07\Spectrum Survey - 2016-12-07 (1 MHz, N Atlantic &` | yes |
| 2016-12-08 16:08:12 | Eastern Australia → Tasman Sea | 161.95–162.05 MHz | EU test 2 | `Misc\EU Tests\EU Spectrum Survey Test - 2` | no (94.7% blank) |
| 2016-12-08 21:47:45 | North Atlantic, south-east of Greenland | 161.95–162.05 MHz | FU test 2016-12-08 (1) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-08 (1)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-13 17:55:25 | Central Indian Ocean, Maldives to Chagos | 161.95–162.05 MHz | FU test 2016-12-13 (1) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-13 (1)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-13 18:07:00 | Southern Indian Ocean, south-west of Australia | 161.95–162.05 MHz | FU test 2016-12-13 (2) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-13 (2)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-13 18:25:20 | South Pacific, east of New Zealand | 161.95–162.05 MHz | FU test 2016-12-13 (3) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-13 (3)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-13 19:48:09 | Southern Ocean, south of Australia | 161.95–162.05 MHz | FU test 2016-12-13 (4) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-13 (4)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-13 20:01:19 | South Pacific, north-east of New Zealand | 161.95–162.05 MHz | FU test 2016-12-13 (5) | `Misc\FU Tests\FU Spectrum Survey Tests\2016-12-13 (5)` | no (no transmissions, 92 s open-ocean test) |
| 2016-12-14 15:02:35 | Eastern Atlantic → Europe → Southern Russia | 161.95–162.05 MHz | 0.1MHz, N Atlantic… | `2016-12-14\Spectrum Survey - 2016-12-14 (0.1MHz, N Atlantic &` | yes |
| 2016-12-15 15:47:12 | Eastern Atlantic → Europe → Middle East | 161.5–162.5 MHz | 1 MHz, N Atlantic… | `2016-12-15\Spectrum Survey - 2016-12-15 (1 MHz, N Atlantic &` | yes |
| 2017-02-21 20:20:38 | Southern Ocean, south of Africa | 161.5–162.5 MHz | survey | `2017-02-21` | yes |
| 2017-02-22 13:33:15 | South Pacific → Eastern Pacific | 161.5–162.5 MHz | survey | `2017-02-22` | yes |
| 2017-03-02 23:24:35 | South Pacific → Patagonia → South Atlantic | 156–162.5 MHz | survey | `2017-03-02` | yes |
| 2017-04-06 22:01:52 | Mexico → North America → Labrador Sea | 144–148 MHz | U.S. Ham Radio - 144-148 MHz | `U.S. Ham Radio - 144-148 MHz - 2017-04-06\Spectrum Data` | yes |
| 2017-04-04 17:40:08 | Eastern Atlantic → Europe → Kazakhstan | 150–155 MHz | Animal Tracking Test - 163-165 MHz | `RF Sweeps\Animal Tracking Test - 163-165 MHz` | yes |
| 2017-04-04 19:20:43 | Germany → Ukraine → Caspian Sea | 150–155 MHz | Avian Tracking Test - 150-155 MHz | `RF Sweeps\Avian Tracking Test - 150-155 MHz` | yes |
| 2017-04-06 20:49:05 | France → Balkans → Turkey | 144–146 MHz | Europe Ham Radio - 144-146 MHz | `RF Sweeps\Europe Ham Radio - 144-146 MHz - 2017-04-06` | yes |
| 2017-04-18 23:20:20 | South Atlantic, past Tristan da Cunha | 161.95–162.05 MHz | Tristan | `RF Sweeps\Tristan` | yes |
| 2017-04-28 20:51:08 | Caribbean Sea → Colombia → Brazil | 161.95–162.05 MHz | JapanPass_Test | `RF Sweeps\JapanPass_Test` | yes |
| 2017-04-28 21:54:19 | Sea of Japan → Japan → Kuril Islands | 161.95–162.05 MHz | Japan_Sweep_1 - 2017-04-28-2154 - 162 MHz - 0.1 MH | `RF Sweeps\Japan Sweeps\Japan_Sweep_1 - 2017-04-28-2154 - 162 MHz - 0.1 MH` | yes |
| 2017-05-02 19:49:35 | Indonesia → Japan → North Pacific | 161.5–162.5 MHz | Japan_Sweep_2 - 2017-05-02-1959 - 162 MHz - 1 MHz | `RF Sweeps\Japan Sweeps\Japan_Sweep_2 - 2017-05-02-1959 - 162 MHz - 1 MHz` | yes |
| 2017-05-03 18:56:26 | Indonesia → Philippines → North Pacific | 161–163 MHz | Japan_Sweep_3 - 2017-05-03-1856 - 162 MHz - 2 MHz | `RF Sweeps\Japan Sweeps\Japan_Sweep_3 - 2017-05-03-1856 - 162 MHz - 2 MHz` | yes |

The recordings from folders starting `RF Sweeps` were added later (8 of them). That folder also holds test recordings that are not listed here: about a minute or less each, almost no signal, or mostly blank.
