#!/usr/bin/env python3
"""
Seed school data for Bangalore from OpenStreetMap.
Run once (or every 30 days to refresh cache).

Usage:
    python scripts/fetch_schools.py
    python scripts/fetch_schools.py --refresh   # force re-fetch even if cache is fresh
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.db.schema import init_db
from src.schools.fetcher import fetch_schools, load_schools_into_db


def main():
    parser = argparse.ArgumentParser(description="Fetch Bangalore schools from OpenStreetMap")
    parser.add_argument("--refresh", action="store_true", help="Force re-fetch ignoring cache")
    args = parser.parse_args()

    print("Initialising database...")
    init_db()

    schools = fetch_schools(force_refresh=args.refresh)
    load_schools_into_db(schools)

    print(f"\nDone. {len(schools)} schools available.")
    print("Run 'python scripts/search.py --help' to search listings near a school.")


if __name__ == "__main__":
    main()
