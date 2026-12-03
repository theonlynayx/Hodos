# Phase I verification

| Gate | State | Evidence |
| --- | --- | --- |
| A · Geographic foundation | PASS | Confirmed campus point cross-checked against the school and the OSM polygon, EPSG:5179 control point and round-trip tests, and valid metric and geographic geometries. |
| B · Road acquisition | PASS | Actual Overpass acquisition, reproducible identifiers, clipped lines, verified raw fingerprint, local cache reuse and simulated provider failure with offline fallback. |
| C · Geographic assessment | PASS | Deterministic association, metadata, deduplication, compatible pooling, incompatible comparison and missingness fixtures. Native illustrative association check is recorded with the desktop run. |
| D · Windows desktop | PASS | Native MapLibre renderer, new confirmed site, cached network, thematic layer and segment selection, illustrative observation, and five formats exported. |
| E · Engineering and documentation | PASS | 83 Python, seven frontend and two Rust tests, static checks, application build, strict MkDocs and protected geographic evidence. |

## Jinju geographic demonstration

Jinju Elementary School (진주초등학교), 7 Jinju-seongno 24beon-gil, Jinju, South Korea. The school publishes the address. The campus footprint is OSM way 460155799, version 5. The confirmed inside-campus reference is longitude 128.078513°, latitude 35.192736°. A chosen campus point serves as the geometry origin. It carries no official school-zone or field-study implication. [School source](https://jinju-p.gne.go.kr/jinju-p/main.do) · [OSM way](https://www.openstreetmap.org/way/460155799)

| Measure | Observed |
| --- | --- |
| CRS and radius | EPSG:5179, 500.00 m |
| Projected polygon area | 785,319.31 m² |
| Raw Overpass payload | 211,830 bytes, provider snapshot time 2026-12-03 13:42:07 UTC |
| Highway ways | 286 returned, zero malformed or unusable source records |
| Output geometry | 482 positive clipped segments, 25,085.48 m summed OSM geometry |
| Crossing candidates | Four tagged nodes in the bounding rectangle, zero within the clipped buffer |
| Offline behavior | A repeated read used the same cached snapshot without a provider request. A simulated provider failure retained that snapshot. |

The initial public endpoint failed and one alternate returned a non-JSON body. The configured VK Maps Overpass endpoint supplied the actual extracts. The geographic validation preserved the initial network, then requested crossing nodes in a revised query. The segment sum includes OSM paths and possible coincident features. The retrieved OSM metadata does not establish actual presence or absence of infrastructure. [Overpass data terms](https://www.openstreetmap.org/copyright)

Run `engine/.venv/Scripts/python.exe tests/geography-real.py` against the stored verified school record and active snapshot. The protected `artifacts/geography/verification/` directory retains raw records, source fingerprints, exported layers and a summary. Unit data are synthetic. No public demonstration media with verified Jinju media provenance were used to assess local road safety.

The Windows harness used the same cached network, attached a foreign demonstrator clip with an explicitly illustrative location, verified the selected segment's SRRI remained null, and exported area, roads, assessments, project JSON and CSV. Run `node scripts/hodos.mjs check` and `node tests/desktop-runtime.mjs` to repeat the engineering and native checks on the provisioned site. The native map capture, summary and exports are under `artifacts/geography/verification/native/`.
