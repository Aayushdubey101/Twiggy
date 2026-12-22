# Twiggy V1 Dataset Directory

## Current Dataset Status

The official hackathon release URL returned `404 Not Found` during Phase 2 setup.
To unblock local development and testing, `data/raw/` is populated by:

```powershell
backend\.venv\Scripts\python.exe scripts\database\generate_dev_dataset.py
```

This generates a deterministic **local development dataset** (configurable via `--scale` and `--dishes-per-restaurant`):
- **1,200 restaurants** across **15 Indian cities** (Prayagraj: 320, Lucknow: 120, Kanpur: 100, Varanasi: 100, Noida: 80, Delhi: 80, Jaipur: 60, Agra/Gurugram/Mumbai: 50 each, Udaipur/Pune/Bengaluru/Hyderabad: 40 each, Kolkata: 30)
- **30,000 dishes** (25 per restaurant) with integer paise prices, dietary labels (`veg`, `jain`, `eggetarian`, `nonveg`), spice levels, and allergen metadata (including intentional `null` entries to test unknown-allergen safety guardrails).

## Folder Structure

- `data/twiggy_genie_v1/`: Official Twiggy V1 dataset (`restaurants.{json,csv}`, `dishes.{json,csv}`, `intents.json`, `README.md`). Imported by `scripts/database/import_official_dataset.py` and referenced by `scripts/evaluation/build_eval_suite.py`.
- `data/raw/`: Local generated development dataset (`restaurants.{json,csv}`, `dishes.{json,csv}`).
- `data/raw/osm_cache/`: Cached OpenStreetMap Overpass city payloads (`24` cities) for reproducible offline re-imports.
- `data/processed/`: Validation reports (`data_validation_report.json`).
- `data/schemas/`: JSON schemas (`restaurant.schema.json`, `dish.schema.json`).

## Replacing With the Official Dataset

The official dataset is stored directly in `data/twiggy_genie_v1/`. To import it cleanly after deployment or DB setup, run:

```powershell
backend\.venv\Scripts\python.exe scripts\database\import_official_dataset.py
```

For the local generated dev dataset, run `scripts/database/seed_database.py` and `scripts/search/index_catalog.py`.
