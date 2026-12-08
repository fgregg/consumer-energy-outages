"""Append Consumers Energy outage-map snapshots to a SQLite database.

usage: python scripts/ingest.py consumers_outages.db (ce_YYYYMMDDHHMMSS.json | DIR) [...]

Each file is one GeoJSON snapshot of the CEOutageMap ArcGIS layer. The snapshot time
is taken from the file name (UTC). Re-ingesting a snapshot already in the database is
a no-op, so this is safe to rerun.
"""

import datetime
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
    id INTEGER PRIMARY KEY,
    retrieved_at TEXT NOT NULL UNIQUE,      -- UTC, ISO 8601
    n_outages INTEGER,                      -- number of features
    n_customers INTEGER,                    -- sum of CUSTOMER_COUNT
    error TEXT                              -- set when the snapshot was an error or unparseable
);
CREATE TABLE IF NOT EXISTS outage (
    id INTEGER PRIMARY KEY,
    snapshot_id INTEGER NOT NULL REFERENCES snapshot(id),
    objectid INTEGER,
    job_id TEXT,                -- stable across snapshots for the same outage
    customer_count INTEGER,
    crew_assigned INTEGER,
    group_level INTEGER,
    needs_updated INTEGER,
    outage_time TEXT,           -- UTC ISO 8601 (from epoch ms)
    est_time_restoration TEXT,  -- UTC ISO 8601 (from epoch ms)
    est_time_etr TEXT,
    cause_cd TEXT,
    cause_desc TEXT,
    display_storm_messaging TEXT,
    headquarter TEXT,
    shape_area REAL,
    shape_length REAL,
    lat REAL,                   -- mean of the outer-ring vertices
    lon REAL,
    geometry_id INTEGER REFERENCES geometry(id),
    extra TEXT                  -- JSON of any properties not captured above
);
-- outage polygons repeat unchanged across snapshots, so each distinct one is stored once
CREATE TABLE IF NOT EXISTS geometry (
    id INTEGER PRIMARY KEY,
    sha1 TEXT NOT NULL UNIQUE,
    geojson TEXT NOT NULL       -- GeoJSON geometry, as served (3-decimal precision)
);
CREATE VIEW IF NOT EXISTS outage_with_geometry AS
    SELECT outage.*, geometry.geojson AS geometry
    FROM outage LEFT JOIN geometry ON geometry.id = outage.geometry_id;
CREATE INDEX IF NOT EXISTS outage_snapshot_idx ON outage(snapshot_id);
"""

KNOWN = {"OBJECTID", "CUSTOMER_COUNT", "CREW_ASSIGNED", "GROUP_LEVEL", "SHAPE.STArea()",
         "SHAPE.STLength()", "JOB_ID", "NEEDS_UPDATED", "EST_TIME_RESTORATION", "CAUSE_CD",
         "CAUSE_DESC", "OUTAGE_TIME", "EST_TIME_ETR", "DisplayStormMessaging", "HEADQUARTER",
         "SHAPE"}
STAMP = re.compile(r"(\d{14})\.json$")


def iso(ms):
    if ms in (None, ""):
        return None
    try:
        return datetime.datetime.fromtimestamp(int(ms) / 1000, datetime.timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return str(ms)


def centroid(geometry):
    if not geometry:
        return None, None
    coords = geometry.get("coordinates") or []
    if geometry.get("type") == "MultiPolygon":
        coords = coords[0] if coords else []
    ring = coords[0] if coords else []
    if not ring:
        return None, None
    return (sum(p[1] for p in ring) / len(ring), sum(p[0] for p in ring) / len(ring))


def geometry_id(conn, geometry):
    if not geometry:
        return None
    text = json.dumps(geometry, separators=(",", ":"))
    digest = hashlib.sha1(text.encode()).hexdigest()
    row = conn.execute("SELECT id FROM geometry WHERE sha1 = ?", (digest,)).fetchone()
    if row:
        return row[0]
    return conn.execute("INSERT INTO geometry (sha1, geojson) VALUES (?, ?)",
                        (digest, text)).lastrowid


def ingest(conn, path):
    match = STAMP.search(path.name)
    if not match:
        print(f"skipping {path}: no timestamp in name", file=sys.stderr)
        return False
    retrieved_at = (datetime.datetime.strptime(match.group(1), "%Y%m%d%H%M%S")
                    .replace(tzinfo=datetime.timezone.utc).isoformat())
    if conn.execute("SELECT 1 FROM snapshot WHERE retrieved_at = ?", (retrieved_at,)).fetchone():
        return False

    try:
        data = json.loads(path.read_text())
        if "features" not in data:
            raise ValueError(json.dumps(data)[:500])
    except (ValueError, UnicodeDecodeError, TypeError) as error:
        conn.execute("INSERT INTO snapshot (retrieved_at, error) VALUES (?, ?)",
                     (retrieved_at, str(error)[:500]))
        return True

    features = data["features"]
    snapshot_id = conn.execute(
        "INSERT INTO snapshot (retrieved_at, n_outages, n_customers) VALUES (?, ?, ?)",
        (retrieved_at, len(features),
         sum((f.get("properties") or {}).get("CUSTOMER_COUNT") or 0 for f in features)),
    ).lastrowid

    for feature in features:
        p = feature.get("properties") or {}
        geometry = feature.get("geometry")
        lat, lon = centroid(geometry)
        extra = {k: v for k, v in p.items() if k not in KNOWN}
        conn.execute(
            """INSERT INTO outage (snapshot_id, objectid, job_id, customer_count, crew_assigned,
                   group_level, needs_updated, outage_time, est_time_restoration, est_time_etr,
                   cause_cd, cause_desc, display_storm_messaging, headquarter, shape_area,
                   shape_length, lat, lon, geometry_id, extra)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (snapshot_id, p.get("OBJECTID"), p.get("JOB_ID"), p.get("CUSTOMER_COUNT"),
             p.get("CREW_ASSIGNED"), p.get("GROUP_LEVEL"), p.get("NEEDS_UPDATED"),
             iso(p.get("OUTAGE_TIME")), iso(p.get("EST_TIME_RESTORATION")),
             iso(p.get("EST_TIME_ETR")), p.get("CAUSE_CD"), p.get("CAUSE_DESC"),
             p.get("DisplayStormMessaging"), p.get("HEADQUARTER"), p.get("SHAPE.STArea()"),
             p.get("SHAPE.STLength()"), lat, lon,
             geometry_id(conn, geometry),
             json.dumps(extra) if extra else None),
        )
    return True


def main():
    conn = sqlite3.connect(sys.argv[1])
    conn.executescript(SCHEMA)
    paths = []
    for name in sys.argv[2:]:
        path = Path(name)
        paths.extend(sorted(path.glob("ce_*.json")) if path.is_dir() else [path])
    added = 0
    for path in sorted(paths, key=lambda p: p.name):
        with conn:
            added += ingest(conn, path)
    print(f"added {added} snapshot(s)", file=sys.stderr)


if __name__ == "__main__":
    main()
