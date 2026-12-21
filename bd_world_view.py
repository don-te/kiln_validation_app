"""
🗺️ Bangladesh World View: the kiln lifecycle map (year slider, division dropdown, yearly Esri Wayback
satellite imagery, kiln boxes coloured by technology) embedded in the 🇧🇩 Bangladesh Review section.

Built live from the Bangladesh Review results file: validated kilns use their validated lifecycle;
kilns not validated yet use the model prediction. The page is rebuilt only when the results file changes
(cache keyed on its mtime).

Assets (in ./bd_world_view/): template.html (page + map code), leaflet.js / leaflet.css (inlined,
so the map needs no CDN; only the satellite tiles come from the internet).
"""

import html
import json
import math
from datetime import datetime
from pathlib import Path

import shapely
import streamlit as st
from shapely.geometry import mapping, shape

ASSETS = Path(__file__).resolve().parent / "bd_world_view"
KILNS_ROOT = Path("/home/rishabh.mondal/Brick-Kilns-project/ijcai_2025_kilns")
GDF_CSV = KILNS_ROOT / "after_hand_validation_data/gdf_kilns_new.csv"  # hand-validated geo boxes + class
BBOX_CSV = KILNS_ROOT / "temporal-analysis/data_all/lat_lon_all_locations_with_bbox.csv"  # pixel boxes (fallback)

TYPES = ["FCBK", "CFCBK", "Zigzag", "Other"]  # index = type code in the payload
YEARS = list(range(2014, 2027))
# Esri World Imagery Wayback releases: the same March releases the yearly review images come from.
WAYBACK = {
    2014: (4230, "2014-03-26"), 2015: (15084, "2015-03-18"), 2016: (19085, "2016-03-16"),
    2017: (29387, "2017-03-15"), 2018: (8255, "2018-03-14"), 2019: (4383, "2019-03-13"),
    2020: (16062, "2020-03-23"), 2021: (5359, "2021-03-17"), 2022: (10321, "2022-03-16"),
    2023: (44873, "2023-03-15"), 2024: (13968, "2024-03-28"), 2025: (6543, "2025-03-27"),
    2026: (22869, "2026-03-26"),
}

# ---- Web-Mercator helpers: same maths as the tile download (zoom 17, 256 px tiles, 257 px crops) ----
_Z, _TILE, _CROP = 17, 256, 257
_WORLD_PX = _TILE * 2 ** _Z


def _lonlat_to_px(lon, lat):
    x = (lon + 180.0) / 360.0 * _WORLD_PX
    lr = math.radians(lat)
    y = (1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * _WORLD_PX
    return x, y


def _px_to_lonlat(x, y):
    return x / _WORLD_PX * 360.0 - 180.0, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / _WORLD_PX))))


def _pixel_box_to_geo(lat, lon, bb):
    """bb = [x_min, y_min, x_max, y_max] in the 257 px crop centred on (lat, lon) -> (s, w, n, e)."""
    gx, gy = _lonlat_to_px(lon, lat)
    left, top = round(gx) - _CROP // 2, round(gy) - _CROP // 2
    w, n = _px_to_lonlat(left + bb[0], top + bb[1])
    e, s = _px_to_lonlat(left + bb[2], top + bb[3])
    return s, w, n, e


def _pick_pixel_box(raw):
    try:
        boxes = json.loads(raw)
    except Exception:
        return None
    boxes = [b for b in boxes if len(b) == 4 and (b[2] - b[0]) > 1 and (b[3] - b[1]) > 1]
    if not boxes:
        return None
    c = _CROP / 2
    return min(boxes, key=lambda b: ((b[0] + b[2]) / 2 - c) ** 2 + ((b[1] + b[3]) / 2 - c) ** 2)


def _yr(v):
    """Valid year int, else 0."""
    try:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return 0
        v = int(v)
        return v if 1990 <= v <= 2030 else 0
    except (TypeError, ValueError):
        return 0


# ---- cached static inputs ----
@st.cache_data(show_spinner="🗺️ Loading kiln footprints…")
def _load_boxes(keys):
    """lat_lon -> (s, w, n, e): hand boxes first, georeferenced pixel boxes as fallback, else a ~70 m box."""
    import pandas as pd
    want = set(keys)
    out = {}
    g = pd.read_csv(GDF_CSV)
    g["lat_lon"] = [f"{a:.6f}_{b:.6f}" for a, b in zip(g.center_lat, g.center_lon)]
    for r in g[g.lat_lon.isin(want)].drop_duplicates("lat_lon").itertuples(index=False):
        out[r.lat_lon] = (r.min_lat, r.min_lon, r.max_lat, r.max_lon)
    missing = want - set(out)
    if missing:
        b = pd.read_csv(BBOX_CSV)
        for r in b[b.lat_lon.isin(missing)].drop_duplicates("lat_lon").itertuples(index=False):
            bb = _pick_pixel_box(r.bbox_json)
            if bb is not None:
                lat, lon = map(float, r.lat_lon.split("_"))
                out[r.lat_lon] = _pixel_box_to_geo(lat, lon, bb)
    for k in want - set(out):
        lat, lon = map(float, k.split("_"))
        d = 0.00032
        dl = d / math.cos(math.radians(lat))
        out[k] = (lat - d, lon - dl, lat + d, lon + dl)
    return out


@st.cache_data(show_spinner=False)
def _load_outline(path_str, tol):
    gj = json.loads(Path(path_str).read_text())
    geom = shapely.union_all([shape(f["geometry"]) for f in gj["features"]])
    simple = shapely.set_precision(geom.simplify(tol, preserve_topology=True), 1e-4)
    minx, miny, maxx, maxy = geom.bounds
    return mapping(simple), [[miny, minx], [maxy, maxx]]


@st.cache_data(show_spinner="🗺️ Building Bangladesh world view…", max_entries=8)
def _build_html(results_mtime, keys, start_id, region_dir, divisions, source_name, *, _validated, _df, _div_locs):
    """Whole map page as one HTML string. Cache key: results mtime + location set + start division."""
    pred = (_df[_df["lat_lon"].isin(set(keys))].drop_duplicates("lat_lon").set_index("lat_lon")
            if "lat_lon" in _df.columns else None)
    boxes = _load_boxes(keys)
    validators, vidx = [], {}
    kilns, kept = [], {}
    for key in keys:
        v = _validated.get(key)
        p = pred.loc[key] if (pred is not None and key in pred.index) else None
        model_type = p["appearance_type"] if (p is not None and p["appearance_type"] in TYPES) else None
        if v is not None:
            if v.get("presence") is False:
                continue
            t = v.get("kiln_type")
            t = t if t in TYPES else (model_type or "FCBK")
            ay = _yr(v.get("appearance_year")) or (_yr(p["appearance_year"]) if p is not None else 0) or YEARS[0]
            ty = _yr(v.get("transition_year"))
            dy = _yr(v.get("demolished_year")) if (v.get("demolished") or v.get("demolished_year")) else 0
            src, review = 1, int(bool(v.get("needs_expert_review")))
            name = html.escape(str(v.get("validator", "?")))  # user-typed: escape before it reaches innerHTML
            if name not in vidx:
                vidx[name] = len(validators)
                validators.append(name)
            vi = vidx[name]
        else:
            if p is None or not bool(p["presence"]) or model_type is None:
                continue
            t = model_type
            ay = _yr(p["appearance_year"]) or YEARS[0]
            ty = _yr(p["type_transition_year_after"])
            dy = _yr(p["demolished_year"]) if bool(p["demolished"]) else 0
            src, review, vi = 0, 0, -1
        if t == "Zigzag":
            ty = 0
        ay = max(ay, YEARS[0])
        lat, lon = map(float, key.split("_"))
        s, w, n, e = boxes[key]
        conf = 0 if (p is None or str(p.get("confidence", "high")) == "high") else 1
        kept[key] = len(kilns)
        kilns.append([round(lat, 6), round(lon, 6), round(s, 6), round(w, 6), round(n, 6), round(e, 6),
                      ay, TYPES.index(t), ty, dy, src, review, conf, vi])

    rdir = Path(region_dir)
    regions = {}
    outline, bounds = _load_outline(str(rdir / "bangladesh.geojson"), 0.004)
    regions["bangladesh"] = {"label": "All Bangladesh", "bounds": bounds, "outline": outline,
                             "idx": list(range(len(kilns)))}
    for label, fname in divisions:
        outline, bounds = _load_outline(str(rdir / fname), 0.002)
        regions[label.lower()] = {"label": label, "bounds": bounds, "outline": outline,
                                  "idx": [kept[k] for k in _div_locs.get(label, []) if k in kept]}

    payload = {
        "types": TYPES, "years": YEARS,
        "wayback": {str(y): {"id": i, "date": d} for y, (i, d) in WAYBACK.items()},
        "kilns": kilns, "validators": validators,
        "regions": regions, "start": start_id,
        "source": html.escape(source_name), "built": datetime.now().strftime("%d %b %Y %H:%M"),
    }
    data_js = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    tpl = (ASSETS / "template.html").read_text()
    return (tpl.replace("/*__LEAFLET_CSS__*/", (ASSETS / "leaflet.css").read_text())
               .replace("/*__LEAFLET_JS__*/", (ASSETS / "leaflet.js").read_text())
               .replace("/*__DATA__*/", "const DATA = " + data_js + ";"))


def render_bd_world_view(validated, bd_all, df, region_dir, division_files, filter_by_region,
                         start_division, results_path, height=860):
    """division_files: {label: geojson filename} for the 8 divisions. start_division: label or None (all)."""
    divisions = tuple((label, f) for label, f in division_files.items() if f)
    div_locs = {label: filter_by_region(f, tuple(bd_all)) for label, f in divisions}
    start_id = start_division.lower() if division_files.get(start_division) else "bangladesh"
    mtime = results_path.stat().st_mtime if results_path.exists() else 0
    page = _build_html(mtime, tuple(bd_all), start_id, str(region_dir), divisions, results_path.name,
                       _validated=validated, _df=df, _div_locs=div_locs)
    st.caption("Drag the year slider or press ▶ Play · pick a division in the map panel · click a kiln for its "
               "history and Kiln ID · satellite imagery needs internet.")
    st.iframe(page, height=height)
