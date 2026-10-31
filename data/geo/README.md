# data/geo

Coordinates in `data/city/*/assets.json` are synthetic: drawn around per-sector cluster centres
inside a Mumbai-like bounding box (lat 18.90-19.30, lon 72.78-72.98; `config/city_design.yaml`)
and not derived from any real site. No OpenStreetMap data is used, so no ATTRIBUTION.txt is
required. If OSM is ever used for realism, points must be renamed and jittered >= 300 m and the
attribution written to `data/geo/ATTRIBUTION.txt` (research.md §6.6, phase 1 P1-B5).
