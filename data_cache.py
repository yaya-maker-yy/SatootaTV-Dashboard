"""
SQLite-based caching and historical data storage for SatootaTV Dashboard.
Handles API response caching (TTL-based) and daily snapshots for trend analysis.
"""

from __future__ import annotations

import json
import sqlite3
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent / "satootatv_cache.db"


def get_connection() -> sqlite3.Connection:
    """Get a database connection, creating tables if needed."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    _init_tables(conn)
    return conn


def _init_tables(conn: sqlite3.Connection):
    """Create tables if they don't exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS channel_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            channel_id TEXT NOT NULL,
            subscriber_count INTEGER,
            total_views INTEGER,
            video_count INTEGER,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(date, channel_id)
        );

        CREATE TABLE IF NOT EXISTS video_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            video_id TEXT NOT NULL,
            title TEXT,
            views INTEGER,
            likes INTEGER,
            comments INTEGER,
            duration_seconds INTEGER,
            is_short BOOLEAN,
            published_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(date, video_id)
        );

        CREATE TABLE IF NOT EXISTS api_cache (
            cache_key TEXT PRIMARY KEY,
            response_json TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            ttl_seconds INTEGER DEFAULT 3600
        );
    """
    )
    conn.commit()


# ── Channel Snapshots ────────────────────────────────────────────────────────


def save_channel_snapshot(channel_id: str, stats: dict):
    """Save today's channel stats. Skips if already saved today."""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO channel_snapshots
               (date, channel_id, subscriber_count, total_views, video_count)
               VALUES (?, ?, ?, ?, ?)""",
            (
                today,
                channel_id,
                stats.get("subscriber_count", 0),
                stats.get("total_views", 0),
                stats.get("video_count", 0),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_channel_history(channel_id: str, days: int = 90) -> list[dict]:
    """Get historical channel snapshots for trend analysis."""
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT date, subscriber_count, total_views, video_count
               FROM channel_snapshots
               WHERE channel_id = ? AND date >= ?
               ORDER BY date ASC""",
            (channel_id, since),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ── Video Stats Snapshots ────────────────────────────────────────────────────


def save_video_stats(videos: list[dict]):
    """Save today's per-video stats. Skips videos already saved today."""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        for v in videos:
            conn.execute(
                """INSERT OR IGNORE INTO video_stats
                   (date, video_id, title, views, likes, comments,
                    duration_seconds, is_short, published_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    today,
                    v["video_id"],
                    v["title"],
                    v["views"],
                    v["likes"],
                    v["comments"],
                    v["duration_seconds"],
                    v["is_short"],
                    v.get("published_at", ""),
                ),
            )
        conn.commit()
    finally:
        conn.close()


def get_video_history(video_id: str, days: int = 90) -> list[dict]:
    """Get historical stats for a specific video."""
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT date, views, likes, comments
               FROM video_stats
               WHERE video_id = ? AND date >= ?
               ORDER BY date ASC""",
            (video_id, since),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


# ── API Response Cache ───────────────────────────────────────────────────────


def cache_get(key: str) -> dict | None:
    """Get a cached API response if it exists and hasn't expired."""
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT response_json, created_at, ttl_seconds
               FROM api_cache WHERE cache_key = ?""",
            (key,),
        ).fetchone()
        if not row:
            return None

        created = datetime.fromisoformat(row["created_at"])
        if datetime.now() - created > timedelta(seconds=row["ttl_seconds"]):
            # Expired — delete and return None
            conn.execute("DELETE FROM api_cache WHERE cache_key = ?", (key,))
            conn.commit()
            return None

        return json.loads(row["response_json"])
    finally:
        conn.close()


def cache_set(key: str, data: dict, ttl_seconds: int = 3600):
    """Cache an API response with a TTL."""
    conn = get_connection()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO api_cache (cache_key, response_json, ttl_seconds)
               VALUES (?, ?, ?)""",
            (key, json.dumps(data, default=str), ttl_seconds),
        )
        conn.commit()
    finally:
        conn.close()


def make_cache_key(*args) -> str:
    """Create a cache key from arbitrary arguments."""
    raw = "|".join(str(a) for a in args)
    return hashlib.md5(raw.encode()).hexdigest()


# ── Cleanup ──────────────────────────────────────────────────────────────────


def cleanup_expired_cache():
    """Remove all expired entries from the API cache."""
    conn = get_connection()
    try:
        conn.execute(
            """DELETE FROM api_cache
               WHERE datetime(created_at, '+' || ttl_seconds || ' seconds') < datetime('now')"""
        )
        conn.commit()
    finally:
        conn.close()
