import json
import sqlite3
from datetime import datetime
from typing import Optional
from .schema import get_connection


# ── Schools ──────────────────────────────────────────────────────────────────

def upsert_school(osm_id: str, name: str, lat: float, lon: float,
                  board: str, school_type: str):
    conn = get_connection()
    conn.execute("""
        INSERT INTO schools (osm_id, name, lat, lon, board, school_type, fetched_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(osm_id) DO UPDATE SET
            name=excluded.name, lat=excluded.lat, lon=excluded.lon,
            board=excluded.board, school_type=excluded.school_type,
            fetched_at=excluded.fetched_at
    """, (osm_id, name, lat, lon, board, school_type, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()


def get_all_schools() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM schools ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_school_by_id(school_id: int) -> Optional[dict]:
    conn = get_connection()
    row = conn.execute("SELECT * FROM schools WHERE id = ?", (school_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


# ── Listings ─────────────────────────────────────────────────────────────────

def upsert_listing(listing: dict) -> int:
    conn = get_connection()
    cur = conn.execute("""
        INSERT INTO listings
            (platform, external_id, listing_type, locality, price, bhk, sqft, lat, lon,
             description, seller_name, seller_type, phone, photo_count,
             posted_date, listing_url, scraped_at)
        VALUES
            (:platform, :external_id, :listing_type, :locality, :price, :bhk, :sqft, :lat, :lon,
             :description, :seller_name, :seller_type, :phone, :photo_count,
             :posted_date, :listing_url, :scraped_at)
        ON CONFLICT(platform, external_id, listing_type) DO UPDATE SET
            price=excluded.price, description=excluded.description,
            photo_count=excluded.photo_count, scraped_at=excluded.scraped_at
    """, listing)
    conn.commit()
    row_id = cur.lastrowid
    conn.close()

    if listing.get("phone"):
        _update_phone_stats(listing["phone"], listing["platform"])

    return row_id


def get_unscored_listings() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM listings WHERE bait_score IS NULL"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_bait_score(listing_id: int, score: float, flags: list[str]):
    conn = get_connection()
    conn.execute(
        "UPDATE listings SET bait_score=?, bait_flags=? WHERE id=?",
        (score, json.dumps(flags), listing_id)
    )
    conn.commit()
    conn.close()


def get_listings_by_locality(locality: str) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM listings WHERE locality LIKE ?", (f"%{locality}%",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_phone_stats() -> dict[str, int]:
    conn = get_connection()
    rows = conn.execute("SELECT phone, listing_count FROM phone_stats").fetchall()
    conn.close()
    return {r["phone"]: r["listing_count"] for r in rows}


def get_locality_median_price(locality: str) -> Optional[float]:
    conn = get_connection()
    row = conn.execute("""
        SELECT AVG(price) as median FROM (
            SELECT price FROM listings
            WHERE locality LIKE ? AND price IS NOT NULL
            ORDER BY price
        )
    """, (f"%{locality}%",)).fetchone()
    conn.close()
    return row["median"] if row and row["median"] else None


# ── Phone stats ───────────────────────────────────────────────────────────────

def _update_phone_stats(phone: str, platform: str):
    conn = get_connection()
    now = datetime.utcnow().isoformat()
    existing = conn.execute(
        "SELECT * FROM phone_stats WHERE phone=?", (phone,)
    ).fetchone()

    if existing:
        platforms = set(json.loads(existing["platforms"] or "[]"))
        platforms.add(platform)
        conn.execute("""
            UPDATE phone_stats
            SET listing_count=listing_count+1, platforms=?, last_seen=?
            WHERE phone=?
        """, (json.dumps(list(platforms)), now, phone))
    else:
        conn.execute("""
            INSERT INTO phone_stats (phone, listing_count, platforms, first_seen, last_seen)
            VALUES (?, 1, ?, ?, ?)
        """, (phone, json.dumps([platform]), now, now))

    conn.commit()
    conn.close()
