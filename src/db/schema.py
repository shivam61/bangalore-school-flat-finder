import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "db.sqlite")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS schools (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            osm_id      TEXT UNIQUE,
            name        TEXT NOT NULL,
            lat         REAL NOT NULL,
            lon         REAL NOT NULL,
            board       TEXT DEFAULT 'Unknown',
            school_type TEXT DEFAULT 'Unknown',
            fetched_at  TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS listings (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            platform     TEXT NOT NULL DEFAULT 'nobroker',
            external_id  TEXT,
            listing_type TEXT NOT NULL DEFAULT 'buy',
            locality     TEXT,
            price        INTEGER,
            bhk          INTEGER,
            sqft         INTEGER,
            lat          REAL,
            lon          REAL,
            description  TEXT,
            seller_name  TEXT,
            seller_type  TEXT,
            phone        TEXT,
            photo_count  INTEGER DEFAULT 0,
            posted_date  TEXT,
            listing_url  TEXT,
            scraped_at   TEXT NOT NULL,
            bait_score   REAL,
            bait_flags   TEXT,
            human_label  TEXT,
            UNIQUE(platform, external_id, listing_type)
        );

        CREATE INDEX IF NOT EXISTS idx_listings_type ON listings(listing_type);

        CREATE TABLE IF NOT EXISTS phone_stats (
            phone         TEXT PRIMARY KEY,
            listing_count INTEGER DEFAULT 1,
            platforms     TEXT,
            first_seen    TEXT,
            last_seen     TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_listings_locality  ON listings(locality);
        CREATE INDEX IF NOT EXISTS idx_listings_phone     ON listings(phone);
        CREATE INDEX IF NOT EXISTS idx_listings_bait      ON listings(bait_score);
        CREATE INDEX IF NOT EXISTS idx_listings_lat_lon   ON listings(lat, lon);
    """)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Database initialised at {DB_PATH}")
