#!/usr/bin/env python3
"""
Scrape buy/rental listings from NoBroker for a Bangalore locality.

Usage:
    python scripts/scrape_listings.py --locality "Koramangala"
    python scripts/scrape_listings.py --locality "Koramangala" --type buy   # default
    python scripts/scrape_listings.py --locality "Indiranagar" --type rent --bhk 2 --max-price 30000
    python scripts/scrape_listings.py --locality "HSR Layout" --max-listings 100
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.db.schema import init_db
from src.db.queries import upsert_listing
from src.scrapers.nobroker import scrape_nobroker, save_raw_listings


def main():
    parser = argparse.ArgumentParser(description="Scrape NoBroker rental listings")
    parser.add_argument("--locality", required=True, help="Locality name e.g. 'Koramangala'")
    parser.add_argument("--type", dest="listing_type", default="buy",
                        choices=["buy", "rent"], help="buy (default) or rent")
    parser.add_argument("--bhk", type=int, help="Number of bedrooms (1, 2, 3)")
    parser.add_argument("--max-price", type=int, help="Max price in INR (sale price or monthly rent)")
    parser.add_argument("--max-listings", type=int, default=50, help="Max listings to scrape")
    parser.add_argument("--no-headless", action="store_true", help="Show browser window (debug)")
    args = parser.parse_args()

    init_db()

    listings = scrape_nobroker(
        locality=args.locality,
        listing_type=args.listing_type,
        bhk=args.bhk,
        max_price=args.max_price,
        max_listings=args.max_listings,
        headless=not args.no_headless,
    )

    if not listings:
        print("No listings found. Try a different locality or check your network.")
        sys.exit(1)

    raw_path = save_raw_listings(listings, args.locality)

    saved = 0
    for listing in listings:
        try:
            upsert_listing(listing)
            saved += 1
        except Exception as e:
            print(f"  Skip listing {listing.get('external_id')}: {e}")

    print(f"\nSaved {saved}/{len(listings)} listings to DB.")
    print(f"Raw JSON: {raw_path}")
    print("Run 'python scripts/score_listings.py' to apply bait detection.")


if __name__ == "__main__":
    main()
