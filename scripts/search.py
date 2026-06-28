#!/usr/bin/env python3
"""
Search for buy/rental listings near a school using actual road distance.
Buy listings are shown first by default (preference), then rentals.

Usage:
    # List all schools to find an ID
    python scripts/search.py --list-schools

    # Search buy listings near a school (default)
    python scripts/search.py --school-id 5 --max-km 3
    python scripts/search.py --school-id 5 --max-km 2 --bhk 2 --max-price 8000000

    # Search only rentals
    python scripts/search.py --school-id 5 --max-km 3 --type rent

    # Show both buy and rent together
    python scripts/search.py --school-id 5 --max-km 3 --type all

    # Search by lat/lon instead of school
    python scripts/search.py --lat 12.9347 --lon 77.6205 --max-km 3
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.db.schema import init_db
from src.db.queries import get_all_schools, get_school_by_id, get_phone_stats
from src.distance.osrm import road_distance_km

try:
    from tabulate import tabulate
    HAS_TABULATE = True
except ImportError:
    HAS_TABULATE = False


def list_schools():
    schools = get_all_schools()
    if not schools:
        print("No schools in DB. Run: python scripts/fetch_schools.py")
        return
    rows = [(s["id"], s["name"], s["board"], s["lat"], s["lon"]) for s in schools]
    if HAS_TABULATE:
        print(tabulate(rows, headers=["ID", "Name", "Board", "Lat", "Lon"], tablefmt="simple"))
    else:
        for r in rows:
            print(f"[{r[0]}] {r[1]} ({r[2]})  {r[3]:.4f},{r[4]:.4f}")


def search_listings(
    origin_lat: float,
    origin_lon: float,
    origin_label: str,
    max_km: float,
    listing_type: str = "buy",
    bhk: int = None,
    max_price: int = None,
    show_bait: bool = False,
):
    from src.db.schema import get_connection
    conn = get_connection()

    query = "SELECT * FROM listings WHERE lat IS NOT NULL AND lon IS NOT NULL"
    params = []
    if listing_type != "all":
        query += " AND listing_type = ?"
        params.append(listing_type)
    if bhk:
        query += " AND bhk = ?"
        params.append(bhk)
    if max_price:
        query += " AND price <= ?"
        params.append(max_price)
    if not show_bait:
        query += " AND (bait_score IS NULL OR bait_score < 0.6)"

    rows = conn.execute(query, params).fetchall()
    conn.close()
    listings = [dict(r) for r in rows]

    if not listings:
        print("No listings match filters. Try scraping first: python scripts/scrape_listings.py")
        return

    print(f"Checking road distance from {origin_label} for {len(listings)} candidates...")
    print("(Results are cached to disk after first lookup)\n")

    results = []
    for l in listings:
        dist = road_distance_km(origin_lat, origin_lon, l["lat"], l["lon"])
        if dist is not None and dist <= max_km:
            results.append({**l, "road_km": round(dist, 2)})

    # Sort: buy first (preference), then rent, then by road distance within each type
    type_order = {"buy": 0, "rent": 1}
    results.sort(key=lambda x: (type_order.get(x.get("listing_type", "rent"), 1), x["road_km"]))

    if not results:
        print(f"No listings within {max_km} km road distance.")
        print("Tip: Increase --max-km or scrape more localities.")
        return

    print(f"Found {len(results)} listings within {max_km} km road distance of {origin_label}\n")

    rows_out = []
    for r in results:
        bait_flag = "BAIT?" if (r.get("bait_score") or 0) >= 0.6 else "ok"
        ltype = r.get("listing_type", "?")
        rows_out.append([
            r["id"],
            ltype.upper(),
            r.get("locality", "-"),
            f"₹{r['price']:,}" if r.get("price") else "-",
            f"{r.get('bhk') or '?'}BHK",
            f"{r['road_km']} km",
            r.get("seller_type", "-"),
            r.get("phone") or "-",
            f"{r.get('bait_score', 0):.2f} {bait_flag}",
            (r.get("listing_url") or "")[:50],
        ])

    headers = ["ID", "Type", "Locality", "Price", "BHK", "Road Dist", "Seller", "Phone", "Bait", "URL"]
    if HAS_TABULATE:
        print(tabulate(rows_out, headers=headers, tablefmt="simple"))
    else:
        print("\t".join(headers))
        for r in rows_out:
            print("\t".join(str(x) for x in r))

    bait_count = sum(1 for r in results if (r.get("bait_score") or 0) >= 0.6)
    print(f"\n{len(results) - bait_count} likely genuine | {bait_count} likely bait")


def main():
    parser = argparse.ArgumentParser(description="Find flats near a Bangalore school")
    parser.add_argument("--list-schools", action="store_true", help="Print all schools and exit")
    parser.add_argument("--school-id", type=int, help="School ID from --list-schools")
    parser.add_argument("--lat", type=float, help="Origin latitude")
    parser.add_argument("--lon", type=float, help="Origin longitude")
    parser.add_argument("--max-km", type=float, default=3.0, help="Max road distance in km")
    parser.add_argument("--type", dest="listing_type", default="buy",
                        choices=["buy", "rent", "all"],
                        help="buy (default), rent, or all")
    parser.add_argument("--bhk", type=int, help="Filter by BHK")
    parser.add_argument("--max-price", type=int, help="Max price in INR (sale or rent)")
    parser.add_argument("--show-bait", action="store_true", help="Include bait-flagged listings")
    args = parser.parse_args()

    init_db()

    if args.list_schools:
        list_schools()
        return

    if args.school_id:
        school = get_school_by_id(args.school_id)
        if not school:
            print(f"School ID {args.school_id} not found. Run --list-schools")
            sys.exit(1)
        origin_lat = school["lat"]
        origin_lon = school["lon"]
        origin_label = school["name"]
    elif args.lat and args.lon:
        origin_lat = args.lat
        origin_lon = args.lon
        origin_label = f"({args.lat}, {args.lon})"
    else:
        print("Provide --school-id or --lat/--lon. Use --list-schools to see school IDs.")
        parser.print_help()
        sys.exit(1)

    search_listings(
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        origin_label=origin_label,
        max_km=args.max_km,
        listing_type=args.listing_type,
        bhk=args.bhk,
        max_price=args.max_price,
        show_bait=args.show_bait,
    )


if __name__ == "__main__":
    main()
