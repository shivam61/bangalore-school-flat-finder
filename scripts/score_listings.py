#!/usr/bin/env python3
"""
Apply bait detection rules to all unscored listings in the database.

Usage:
    python scripts/score_listings.py
    python scripts/score_listings.py --rescore-all   # re-score even already scored listings
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.db.schema import init_db, get_connection
from src.db.queries import (
    get_unscored_listings, get_phone_stats,
    get_locality_median_price, update_bait_score,
)
from src.bait.rules import score_listing, is_bait, explain


def main():
    parser = argparse.ArgumentParser(description="Score listings for bait detection")
    parser.add_argument("--rescore-all", action="store_true",
                        help="Re-score all listings, not just unscored ones")
    args = parser.parse_args()

    init_db()

    if args.rescore_all:
        conn = get_connection()
        rows = conn.execute("SELECT * FROM listings").fetchall()
        listings = [dict(r) for r in rows]
        conn.close()
    else:
        listings = get_unscored_listings()

    if not listings:
        print("No listings to score.")
        return

    print(f"Scoring {len(listings)} listings...")
    phone_stats = get_phone_stats()

    locality_medians = {}
    for l in listings:
        loc = l.get("locality", "")
        if loc not in locality_medians:
            locality_medians[loc] = get_locality_median_price(loc)

    bait_count = 0
    for listing in listings:
        loc = listing.get("locality", "")
        median = locality_medians.get(loc)
        score, flags = score_listing(listing, phone_stats, median)
        update_bait_score(listing["id"], score, flags)

        if is_bait(score):
            bait_count += 1

    genuine = len(listings) - bait_count
    print(f"\nResults: {genuine} genuine / {bait_count} likely bait")
    print(f"Bait rate: {bait_count/len(listings)*100:.1f}%")
    print("\nTop bait signals across all listings:")

    all_flags: dict[str, int] = {}
    for listing in listings:
        _, flags = score_listing(listing, phone_stats, locality_medians.get(listing.get("locality", "")))
        for f in flags:
            all_flags[f] = all_flags.get(f, 0) + 1

    for flag, count in sorted(all_flags.items(), key=lambda x: -x[1])[:10]:
        explanations = explain([flag])
        print(f"  {count:4d}x  {explanations[0]}")


if __name__ == "__main__":
    main()
