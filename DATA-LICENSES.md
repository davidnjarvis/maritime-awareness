# Terms for the data, images and texts

The MIT license in [`LICENSE`](LICENSE) covers **the code only**: the HTML, CSS and JavaScript written for this site and
the programs in `scripts/`. It does not cover the data, images, map tiles or texts below, or other people's libraries.
Longer notes and full third-party license texts are in [`lib/LICENSES.txt`](lib/LICENSES.txt).

If you reuse something from this repository, check its row here first. The same credits, for readers of the site, are in
[`credits.html`](credits.html); keep the two in step.

## Files stored in this repository

| What | Where | Terms |
|---|---|---|
| Ship positions, names and types heard by GLASS | `data/s/`, `data/k/`, `data/t/`, `data/tracks.bin.gz`, `data/names.bin.gz`, `data/g/` and `data/d/` (the same positions by place, and counts of them), `data/datalog_unid.js`, `data/vessel_meta.js` (ship types) | Received by the GLASS payload on the ISS, 2016–17 (JAMSS America, Inc. and partners). The data was abandoned and the company has closed; decoded, cleaned and published here by David Jarvis. **No license is given.** Credit: GLASS payload, David Jarvis. |
| Spectrum survey recordings and analyses | `data/surveys/` | As above. ISS positions in them: see *ISS ground track*. |
| Texts, report, PDF, drawings | `about.html`, `credits.html`, `key.html`, `profile.html`, `report.html`, `survey_*.html`, `spectrum_survey_report.pdf`, the story in `lib/story.js` | © 2026 David Jarvis, not under the MIT license. (The page code around the text is MIT.) |
| Coastlines, closer in | `data/geo/land1.bin.gz`, `L2_*`, `L3_*` | © OpenStreetMap contributors, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); inland water via OpenFreeMap, © [OpenMapTiles](https://openmaptiles.org/). A simplified, changed copy (a *derivative database*): if you share it or a changed version, keep this credit and share it under ODbL. |
| Predicted sea routes | the `kind`, `wn`, `wlat`, `wlon` (and `r…`) columns in `data/s/` and `data/t/` | Worked out on the coastline above, so offered under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), © OpenStreetMap contributors. Some open-sea parts come from [searoute-py](https://github.com/genthalili/searoute-py) (Apache-2.0) on the Marnet network of [Eurostat SeaRoute](https://github.com/eurostat/searoute) (EUPL-1.2). Estimates, not recorded positions. |
| World view, borders, provinces, lakes, cities | `lib/world.js`, `data/geo/` (`borders`, `states`, `lakes`, `cities.json`) | [Natural Earth](https://www.naturalearthdata.com/), public domain; `world.js` via [world-atlas](https://github.com/topojson/world-atlas) (ISC). |
| Exclusive economic zones (EEZ) | `data/eez.js` | Flanders Marine Institute (2023), *Maritime Boundaries Geodatabase: Exclusive Economic Zones (200NM), version 12*, https://doi.org/10.14284/632, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Simplified for display. Marine Regions: "The data has no legal value whatsoever." |
| Shipping lanes | `data/shipping_lanes.js` | Benden, P. (2022), *Global Shipping Lanes*, https://doi.org/10.5281/zenodo.6361763. The author names three different licenses: [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/) on Zenodo, CC BY 4.0 in the repository's LICENSE file, CC BY-SA 4.0 in its README. Until that is cleared up, treat it as **non-commercial**. Chokepoints: U.S. Energy Information Administration, public domain. |
| Fish populations | `data/fish/` | Kaschner, K., Kesner-Reyes, K., Garilao, C., Segschneider, J., Rius-Barile, J., Rees, T., & Froese, R. (2019, October), *AquaMaps: Predicted range maps for aquatic species*, https://www.aquamaps.org, [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/): **non-commercial use only**. Its [terms](https://www.aquamaps.org/main/TermsConditions.php) ask that the maps are clearly identified as coming from AquaMaps, with a link back to each source page (the panel has them). Changed here: 21 species taken from the October 2019 database, probabilities rounded to whole percent and repacked by `scripts/build_fish.py`. |
| Watchlist matches | `data/watchlist.js` | Matches against the US Treasury OFAC SDN list (a US government work, no copyright in the US) and dark gaps found in the GLASS data. The official list is the one [OFAC publishes](https://ofac.treasury.gov/). |
| Insights | `data/insights.js` | Worked out from the GLASS data, with Natural Earth place names and the shipping lanes above; the terms of those apply. |
| ISS ground track | `iss0`, `ilat`, `ilon`, `ialt` columns in `data/s/`; `lat`, `lon`, `alt` in `data/surveys/` | From NASA's record of the station's position: data set ISS_DOSANL_TEPC, Space Radiation Analysis Group, NASA Johnson Space Center (E. Semones), https://doi.org/10.48322/0ba1-1764, from NASA's Space Physics Data Facility, whose [data use policy](https://spdf.gsfc.nasa.gov/data_use_policy.html) makes it public domain ([CC0](https://creativecommons.org/publicdomain/zero/1.0/)) unless otherwise noted, and asks for a citation. Orbit angle and long gaps: state vectors from NASA Human Space Flight's trajectory pages (US government work), copies kept by the Internet Archive. Corrected and smoothed by `scripts/build_iss_track.py`. |
| Earth pictures | `lib/earth_day_*.jpg`, `lib/earth_night_*.jpg`, `lib/bluemarble_*.jpg` | NASA Blue Marble and Black Marble, via NASA GIBS and NASA Earth Observatory. Generally not subject to copyright in the US. Credit NASA; do not suggest that NASA endorses anything. |
| Photo of the COLAIS antenna | `img/colais-antenna-columbus-spacewalk.jpg` | ESA, 21 November 2009, from [eoPortal](https://www.eoportal.org/satellite-missions/iss-colais), which credits it to "ESA, NASA". Not under the MIT license; ESA's own [terms for its images](https://www.esa.int/terms-and-conditions/terms-and-conditions-for-images-and-videos) apply: education, editorial and information only, no commercial use without ESA's written permission. Credit ESA; do not suggest that ESA endorses anything. |
| Photo of the front panel | `img/glass-front-panel-status-lights.jpg` | Courtesy of David Jarvis, 2016. Not under the MIT license; no license is given. |
| Photo of the hardware on the ISS | `img/iss048e045369_rubins_glass.jpg` | NASA, iss048e045369. As above; it also shows a recognizable person, so do not use it to advertise anything. |
| Country codes of ship numbers | `data/vessel_meta.js` (`mids`) | From the ITU Table of Maritime Identification Digits. |
| d3, topojson-client | `lib/d3.min.js`, `lib/topojson-client.min.js` | ISC, © Mike Bostock. |
| Earth shader colors | parts of `index.html` | Adapted from [earth-moon-solar](https://github.com/ethanplusai/earth-moon-solar), MIT, © 2026 Ethan Rogers. |

## Pictures loaded from other servers, not stored here

| What | Terms |
|---|---|
| Satellite view | [EOxCloudless](https://cloudless.eox.at) by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2024), [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): **non-commercial use only**. Commercial use needs a license from EOX. |
| Blue Marble tiles, clouds of the day | NASA Global Imagery Browse Services (GIBS), part of NASA's ESDIS. |
| Sea marks | © [OpenSeaMap](https://www.openseamap.org/), tiles [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/), data © OpenStreetMap contributors, ODbL. Not for navigation. |
| Charts of US waters | NOAA Office of Coast Survey, Chart Display Service. Not for navigation. |
