# consumer-energy-outages

An hourly archive of Consumers Energy's public outage map (an ArcGIS layer), since July 28, 2023.

## Data

Everything is in the [`hourly` release](https://github.com/fgregg/consumer-energy-outages/releases/tag/hourly):

| Asset | What it is |
|---|---|
| `consumers_outages.db.zip` | The full archive as a SQLite database, updated every run |
| `consumers_outages-YYYY-MM.db.gz` | One month of the same database (past months are frozen) |
| `outage_history.csv` | One row per snapshot: time, outages, affected customers |
| `latest.json` | The most recent raw snapshot (GeoJSON) |

### Tables

- **`snapshot`**: one row per scrape (`retrieved_at`, UTC), with totals. `error` is set when the map returned an error or could not be parsed.
- **`outage`**: one row per outage per snapshot: `job_id` (stable across snapshots), `customer_count`, `crew_assigned`, `outage_time`, `est_time_restoration` (ISO 8601, UTC), cause, and a rough `lat`/`lon`.
  - Outage polygons are stored once each in **`geometry`** (`outage.geometry_id`). The view **`outage_with_geometry`** joins them back.

For following outages over time, add an index after downloading:

```sh
sqlite3 consumers_outages.db "CREATE INDEX outage_job_idx ON outage(job_id)"
```

The JSON snapshot files committed to `data/` before December 2026 are kept for reference. They are all included in the database.

## How it runs

`.github/workflows/scrape.yml` downloads the database from the release, appends a new snapshot (`scripts/ingest.py`), rebuilds the small assets (`scripts/export.py`) and uploads everything again.

GitHub silently drops many scheduled workflow runs, so the workflow is triggered hourly by a Cloudflare Worker that lives in [dte-outages](https://github.com/fgregg/dte-outages/tree/main/cloudflare).
