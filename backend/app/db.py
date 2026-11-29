from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .schemas import CommitTripRequest, HouseholdProfile, TripLogItem, TripSummaryResponse

# shortcut: single-file SQLite for MVP persistence, upgrade to Firestore/Postgres for multi-instance deployment
def _db_path() -> Path:
    raw = os.getenv("URBANAIR_DB_PATH", "urbanair.db").strip() or "urbanair.db"
    return Path(raw)


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS households (
            uid TEXT PRIMARY KEY,
            profile_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trip_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL,
            routine_id TEXT NOT NULL,
            title TEXT NOT NULL,
            baseline_dose_ug REAL NOT NULL,
            chosen_dose_ug REAL NOT NULL,
            dose_avoided_ug REAL NOT NULL,
            co2_avoided_g REAL NOT NULL,
            pm25_avoided_g REAL NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def get_household(uid: str) -> HouseholdProfile | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT profile_json FROM households WHERE uid = ?", (uid,)
        ).fetchone()
    if row is None:
        return None
    return HouseholdProfile.model_validate_json(row["profile_json"])


def upsert_household(uid: str, profile: HouseholdProfile) -> HouseholdProfile:
    now = datetime.now(timezone.utc).isoformat()
    payload = profile.model_dump_json()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO households (uid, profile_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(uid) DO UPDATE SET
                profile_json = excluded.profile_json,
                updated_at = excluded.updated_at
            """,
            (uid, payload, now),
        )
        conn.commit()
    return profile


def log_trip(uid: str, req: CommitTripRequest) -> TripLogItem:
    now = datetime.now(timezone.utc).isoformat()
    dose_avoided = max(0.0, round(req.baseline_dose_ug - req.chosen_dose_ug, 2))
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO trip_logs (
                uid, routine_id, title, baseline_dose_ug, chosen_dose_ug,
                dose_avoided_ug, co2_avoided_g, pm25_avoided_g, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                req.routine_id,
                req.title,
                req.baseline_dose_ug,
                req.chosen_dose_ug,
                dose_avoided,
                req.co2_avoided_g,
                req.pm25_avoided_g,
                now,
            ),
        )
        conn.commit()
        trip_id = int(cur.lastrowid)
    return TripLogItem(
        id=trip_id,
        routine_id=req.routine_id,
        title=req.title,
        dose_avoided_ug=dose_avoided,
        co2_avoided_g=req.co2_avoided_g,
        pm25_avoided_g=req.pm25_avoided_g,
        created_at=now,
    )


def get_weekly_summary(uid: str, days: int = 7) -> TripSummaryResponse:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, routine_id, title, dose_avoided_ug, co2_avoided_g, pm25_avoided_g, created_at
            FROM trip_logs
            WHERE uid = ? AND created_at >= ?
            ORDER BY id DESC
            """,
            (uid, cutoff),
        ).fetchall()

    items = [
        TripLogItem(
            id=r["id"],
            routine_id=r["routine_id"],
            title=r["title"],
            dose_avoided_ug=r["dose_avoided_ug"],
            co2_avoided_g=r["co2_avoided_g"],
            pm25_avoided_g=r["pm25_avoided_g"],
            created_at=r["created_at"],
        )
        for r in rows
    ]
    return TripSummaryResponse(
        days=days,
        trips_count=len(items),
        total_dose_avoided_ug=round(sum(i.dose_avoided_ug for i in items), 2),
        total_co2_avoided_g=round(sum(i.co2_avoided_g for i in items), 1),
        total_pm25_avoided_g=round(sum(i.pm25_avoided_g for i in items), 3),
        recent_trips=items[:15],
    )
