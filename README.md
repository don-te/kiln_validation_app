# Kiln Temporal Validation App

A Streamlit app for validating the **lifecycle of brick kilns** in South Asia by hand. For each candidate kiln
location the validator sees 13 yearly satellite images (2014–2026). They record whether a kiln is present, what
type it is, and when it appeared, converted and was demolished. Several validators can work at the same time.
All answers go into one JSON file that is protected by file locks.

---

## Contents

1. [What is validated](#what-is-validated)
2. [Folder layout](#folder-layout)
3. [Data sources (inputs)](#data-sources-inputs)
4. [Results file (output)](#results-file-output)
5. [Running the app](#running-the-app)
6. [Using the app](#using-the-app)
7. [Keyboard shortcuts](#keyboard-shortcuts)
8. [Backup, export and restore](#backup-export-and-restore)
9. [Multi-user safety](#multi-user-safety)
10. [Configuration reference](#configuration-reference)
11. [Troubleshooting](#troubleshooting)
12. [Related folders (not part of this repo)](#related-folders-not-part-of-this-repo)

---

## What is validated

The candidate locations are the kilns in **SentinelKilnDB** (Sentinel imagery, November 2023 – February 2024).
Each one was traced backward through yearly **Esri Wayback** high-resolution tiles (zoom 17, one tile per year,
2014–2026, each taken in March). Kilns that were built and gone before the 2023–24 window are therefore not in
the candidate set.

For every location the validator answers:

| Field | Values | Meaning |
|---|---|---|
| Present? | Yes / No | Is there a brick kiln at the centre of the images at all? |
| Kiln Type | `FCBK`, `CFCBK`, `Zigzag`, `Other` | Fixed Chimney Bull's Trench Kiln (oval), Circular FCBK (round), Zigzag (rectangular block with parallel trench lines), or another design. For a converted kiln, record the **start** type (the type before the conversion). |
| Appearance Year | 2014–2026 | First year the kiln is visible (2014 = already there in the first image). |
| Transition Year | None / 2014–2026 | Year the kiln was rebuilt as Zigzag: the first year the built rectangle is clearly visible. |
| Demolished Year | No / 2014–2026 | Year the kiln was demolished / stopped working. |
| Model prediction OK? | ✓ / ~ / ✗ | Was the model's pre-filled answer right, partly right or wrong (stored as Yes / Partial / No). |
| Notes | free text | Optional. |

Two ways to save:
- **Submit ✓** saves the answer.
- **Doubt ⚠** saves it with `needs_expert_review = true`, so the location goes into the "Needs Review" queue.

---

## Folder layout

```
validation_app/
├── main_validation_app/         ← this repository (the live app)
│   ├── app.py                   Streamlit app (UI, queues, world view, status report, saving)
│   ├── bangladesh_review.py     🇧🇩 Bangladesh Review section (separate module, own results file)
│   ├── bd_world_view.py         🗺️ Bangladesh World View map inside Bangladesh Review
│   ├── bd_world_view/           map page template + Leaflet (inlined into the map page)
│   ├── restore_from_csv.py      Merge a downloaded validation_results.csv back into the results JSON
│   ├── requirements.txt         Python dependencies
│   ├── start.sh / stop.sh / restart.sh / status.sh   systemd service helpers
│   ├── .streamlit/config.toml   Theme (light, black & white) and telemetry off
│   ├── README.md                this file
│   ├── temporal_validation_results.json   RESULTS (git-ignored; see below)
│   ├── temporal_validation_results.json.bak_*   automatic backups (git-ignored)
│   ├── bangladesh_review_results.json   Bangladesh Review RESULTS (git-ignored)
│   ├── validation_results*.csv  CSV exports of the results (git-ignored)
│   └── app_run.log              service log (git-ignored)
├── kiln_policy_demo/            separate project (not in this repo)
└── kiln_review/                 separate project (not in this repo)
```

The results file, its backups, the CSV exports and the log are **never committed**. They hold the human
validation data and validator names (see `.gitignore`).

---

## Data sources (inputs)

All inputs are read-only. They live outside this repository, under `PROJECT_ROOT`
(`/home/rishabh.mondal/Brick-Kilns-project/ijcai_2025_kilns/temporal-analysis`, set in `app.py`):

| What | Path (relative to `PROJECT_ROOT`) | Notes |
|---|---|---|
| Candidate locations + model prediction | `model_prediction_csv/gemini-3m-pro_kiln_sentinelklindb_and_beyond_with_bbox_from_csv_clean.csv` | One row per location; the `lat_lon` key is `"<lat>_<lon>"` with 6 decimals. The prediction is only a starting pre-fill. |
| Yearly tiles | `new_downloaded_all_year_data/all_kilns_<date>_zoom17_buffer25/<lat_lon>_<year>.png` | 13 folders, one per year (dates in `YEAR_FOLDERS`); 257 × 257 px PNGs, kiln at the centre. |
| Region boundaries | `../regions/shapes/*.geojson` | Bangladesh, India, Pakistan, Nepal and Afghanistan are pinned at the top of the list; every other `.geojson` in the folder (for example Indian states) is found automatically. |

Missing years are simply not shown. Images are re-encoded to JPEG in memory before they are sent to the
browser, about 5 times smaller.

---

## Results file (output)

`OUTPUT_PATH = /home/thejastg/validation_app/main_validation_app/temporal_validation_results.json`

```json
{
  "validated": {
    "<lat>_<lon>": {
      "lat": 25.123456,
      "lon": 85.123456,
      "validator": "<name typed at login>",
      "presence": true,
      "appearance_year": 2017,
      "kiln_type": "FCBK",
      "transition_year": 2021,
      "demolished": false,
      "demolished_year": null,
      "model_correct": "Yes",
      "needs_expert_review": false,
      "notes": "",
      "timestamp": "2026-11-20T14:03:11.123456"
    }
  }
}
```

- One entry per location; a later submit for the same location **replaces** the earlier one.
- `demolished` is `true` exactly when a demolished year is chosen.
- `transition_year` / `demolished_year` are `null` when "None" / "No" is chosen.

---

## Running the app

### Requirements

Python 3.10+ with the packages in `requirements.txt` (streamlit, pandas, numpy, pydeck, Pillow, geopandas,
shapely, matplotlib). On the lab server the app runs in the `donte_kiln` conda environment
(`/home/thejastg/.conda/envs/donte_kiln`, Streamlit 1.65).

### As a systemd user service (how the live app runs)

The service is called `kiln-validation-app`. It serves on port **8501**, restarts on failure and starts at boot.
Its unit file lives at `~/.config/systemd/user/kiln-validation-app.service` and is not part of this repository:

```ini
[Unit]
Description=Kiln temporal validation Streamlit app
After=network.target

[Service]
Type=simple
WorkingDirectory=/home/thejastg/validation_app/main_validation_app
ExecStart=/home/thejastg/.conda/envs/donte_kiln/bin/streamlit run app.py --server.port 8501 --server.headless true
Restart=always
RestartSec=5
StandardOutput=append:/home/thejastg/validation_app/main_validation_app/app_run.log
StandardError=append:/home/thejastg/validation_app/main_validation_app/app_run.log

[Install]
WantedBy=default.target
```

| Script | What it does |
|---|---|
| `./start.sh` | `daemon-reload`, enable (start at boot), start, show status |
| `./stop.sh` | Stop the service (it comes back at the next boot unless disabled) |
| `./restart.sh` | `daemon-reload` + restart; use after editing `app.py` |
| `./status.sh` | Service state, port 8501 listener, last 15 log lines |

If the user service should keep running after logout, enable lingering once:
`loginctl enable-linger $USER`.

### Locally / for development

```bash
pip install -r requirements.txt
streamlit run app.py --server.port 8502
```

Change `PROJECT_ROOT` and `OUTPUT_PATH` at the top of `app.py` if the data lives somewhere else. Point
`OUTPUT_PATH` at a scratch file when testing, so the live results are never touched.

---

## Using the app

1. **Log in**: type your name. It is stored as `validator` with every answer. No password is needed.
2. **Choose a mode** in the sidebar:
   - **✍️ Validate**: work through locations one at a time.
   - **🗺️ World View**: a map of all candidate locations coloured by status, progress per country and region,
     a "Start Validating Region ➜" button, and a status report that can be downloaded (PNG / PDF).
   - **🇧🇩 Bangladesh Review**: the same validation flow for Bangladesh kilns only. See
     [Bangladesh Review](#bangladesh-review) below.
3. **Choose a region** (📍 Validation Region). Only locations inside the selected boundary are listed.
4. **Choose a queue** (🎯 Queue Filter):
   - **⚡ Only Unvalidated**: locations nobody has saved yet.
   - **⚠ Needs Review**: locations saved with *Doubt*.
   - **✅ Validated**: locations already saved.
   - **🌐 All Locations**: everything.

   In the two pending queues a location you just submitted stays in the list for a short time (`REVIEW_WINDOW = 5`
   submits), so a quick mistake can still be fixed. The *Recent* buttons jump back to it.
5. **Look at the 13 yearly images**, fill in the controls and press **Submit**, **Doubt** or **Skip**.
   *Present?* is required before saving. The form is pre-filled from the model prediction or from the earlier
   answer for that location.
6. Navigation: **◀ Prev / Next ▶**, **Go to** (index), **Random**, **Shuffle 🔀** (random unvalidated),
   **Unvalidated ⏭** (next unvalidated), **Review ⚠** (first doubtful item).
7. Sidebar extras: progress statistics, **🔄 Refresh stats**, **📥 Download CSV**, **Restore backup**,
   **🌙 Dark background**, **Logout**.

### Bangladesh Review

A copy of the **✍️ Validate** flow, scoped to Bangladesh, in its own module (`bangladesh_review.py`).

- **Kilns:** every prediction-file location inside `bangladesh.geojson` (6,903 at launch). Kilns added to the
  prediction file later appear automatically as unvalidated, as long as their yearly images exist in the usual
  image folders.
- **Division filter** (📍 Division) replaces the region selector: All Bangladesh or one of the 8 divisions.
- **Separate results file:** `bangladesh_review_results.json`. On first open it is created as a copy of the
  existing Bangladesh entries from `temporal_validation_results.json`, so all earlier validations show as done.
  After that the two files are independent: this section never writes to the main results file, and Validate
  never writes to this one. Same entry schema, same file locking.
- Unvalidated kilns behave exactly like Validate (pre-filled from the model prediction, model note shown).
- The sidebar CSV download is `bangladesh_review_results.csv`. *Restore from CSV* here restores only
  `bangladesh_review_results.json`.
- Set the environment variable `BD_REVIEW_RESULTS` to point the section at another file (e.g. for testing).
- **🗺️ World View** (toggle at the top of the section's sidebar): a lifecycle map of Bangladesh kilns with a
  year slider (2014–2026, ▶ Play), a division dropdown, the March Esri Wayback image for each year, and kiln
  boxes coloured by type for that year (FCBK red, CFCBK amber, Zigzag teal, demolished grey dashed). Clicking
  a kiln shows its history, who validated it, and its Kiln ID (`lat_lon`). The map is built live from
  `bangladesh_review_results.json` and rebuilt whenever that file changes. Only the satellite tiles need internet.

---

## Keyboard shortcuts

Shortcuts work anywhere on the page, except while you are typing in a text field.

| Key | Action |
|---|---|
| `Y` / `N` | Present: yes / no |
| `1` `2` `3` `4` | Type: FCBK / CFCBK / Zigzag / Other |
| `S` | Submit and go to the next location |
| `X` | Doubt (save, flagged for expert review) and next |
| `W` | Skip without saving |
| `A` / `D` | Previous / next location |
| `U` | Jump to the next unvalidated location |
| `R` | Random location |

---

## Backup, export and restore

- **Export**: *📥 Download CSV* in the sidebar downloads every saved answer as `validation_results.csv`.
- **Restore from a CSV**: either upload it in the sidebar (*Apply & Restore Backup*) or run it from the
  command line:

  ```bash
  python restore_from_csv.py [path/to/validation_results.csv]
  ```

  CSV rows are **merged** into the existing results: matching locations are updated and the others are kept.
  The current JSON is first saved as `temporal_validation_results.json.bak_<timestamp>`. With no argument the
  script reads `validation_results.csv` from this folder.
- **Full backup of the live folder** (the app can keep running): copy the folder with its metadata:

  ```bash
  cp -a /home/thejastg/validation_app/main_validation_app ~/backups/validation_app_$(date +%Y%m%d)
  ```

---

## Multi-user safety

- Every save takes an **exclusive** `fcntl` lock on the results JSON, re-reads the file, updates the one
  location and writes it back. Two validators saving at the same time therefore do not overwrite each other's
  other entries.
- Reads take a **shared** lock. The parsed file is cached and only re-read when its modification time changes.
- Two people saving the **same** location: the last save wins.

---

## Configuration reference

All settings are constants at the top of `app.py`:

| Constant | Default | Purpose |
|---|---|---|
| `PROJECT_ROOT` | `/home/rishabh.mondal/Brick-Kilns-project/ijcai_2025_kilns/temporal-analysis` | Root of tiles, predictions and regions |
| `IMAGE_PATH` | `PROJECT_ROOT/new_downloaded_all_year_data` | Yearly tile folders |
| `PREDICTION_FILE` | `PROJECT_ROOT/model_prediction_csv/gemini-3m-pro_..._clean.csv` | Candidate locations + model pre-fill |
| `OUTPUT_PATH` | `/home/thejastg/validation_app/main_validation_app/temporal_validation_results.json` | Results file |
| `YEAR_FOLDERS` | 2014 → `all_kilns_2014-03-26_zoom17_buffer25`, … | Tile folder per year |
| `YEARS` | 2014–2026 | Years shown and selectable |
| `TYPES` | `FCBK`, `CFCBK`, `Zigzag`, `Other` | Kiln types |
| `REVIEW_WINDOW` | 5 | How long a just-submitted location stays in the pending queues |
| `REGION_DIR` | `PROJECT_ROOT/../regions/shapes` | GeoJSON boundaries |

`restore_from_csv.py` has its own `TARGET_PATHS` list. Keep it equal to `OUTPUT_PATH`.

---

## Troubleshooting

| Problem | Check |
|---|---|
| Page does not load on 8501 | `./status.sh`; `systemctl --user status kiln-validation-app`; the last lines of `app_run.log` |
| Changes to `app.py` don't show up | `./restart.sh` |
| "Save error" toast | The results JSON must be writable by the service user; check disk space |
| Images missing for a year | The tile `<lat_lon>_<year>.png` does not exist in that year's folder |
| A region shows 0 locations | Does its `.geojson` exist in `REGION_DIR`? It must be a polygon in lon/lat (EPSG:4326) |
| Stats look stale | *🔄 Refresh stats* (results are cached by file modification time) |

---

## Related folders (not part of this repo)

- `/home/thejastg/validation_app_ai/`: a separate **copy** of this app (port 8520, service
  `kiln-validation-app-ai`) that also shows AI-generated labels, with their provenance, next to the human ones.
  It has its own results file and never writes to this one.
- `/home/thejastg/AI_validation/claude_val/`: the AI labeling experiments. They read this app's results and
  `validation_results(9).csv` **read-only** as ground truth.
- `/home/thejastg/backups/`: dated copies of the live folder.

The live app moved from `/home/thejastg/validation_app/` into `main_validation_app/` on 2026-12-19. Older
notes may still use the previous path.
