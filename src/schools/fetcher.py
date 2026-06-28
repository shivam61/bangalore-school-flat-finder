import json
import os
import time
from datetime import datetime, timedelta

import overpy

CACHE_FILE = os.path.join(
    os.path.dirname(__file__), "..", "..", "data", "cache", "schools", "bangalore.json"
)
CACHE_TTL_DAYS = 30

# Bounding box for Greater Bangalore
BBOX = (12.834, 77.460, 13.144, 77.784)

BOARD_KEYWORDS = {
    "CBSE": ["cbse", "central board"],
    "ICSE": ["icse", "cisce"],
    "IB": ["ib ", "international baccalaureate"],
    "State": ["karnataka", "state board", "sslc"],
}


def _cache_is_fresh(path: str, ttl_days: int) -> bool:
    if not os.path.exists(path):
        return False
    mtime = datetime.fromtimestamp(os.path.getmtime(path))
    return datetime.now() - mtime < timedelta(days=ttl_days)


def _infer_board(tags: dict) -> str:
    combined = " ".join(str(v) for v in tags.values()).lower()
    for board, keywords in BOARD_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            return board
    return "Unknown"


def _infer_type(tags: dict) -> str:
    raw = tags.get("school:type", tags.get("isced:level", "")).lower()
    if any(k in raw for k in ["primary", "1", "2"]):
        return "Primary"
    if any(k in raw for k in ["secondary", "3", "4", "5"]):
        return "Secondary"
    if "higher" in raw or "college" in raw:
        return "Higher Secondary"
    return "Unknown"


def _serialize_result(result: overpy.Result) -> list[dict]:
    schools = []
    for node in result.nodes:
        name = node.tags.get("name") or node.tags.get("name:en", "")
        if not name:
            continue
        schools.append({
            "osm_id": f"node/{node.id}",
            "name": name,
            "lat": float(node.lat),
            "lon": float(node.lon),
            "board": _infer_board(node.tags),
            "school_type": _infer_type(node.tags),
            "tags": dict(node.tags),
        })
    for way in result.ways:
        name = way.tags.get("name") or way.tags.get("name:en", "")
        if not name or not way.center_lat:
            continue
        schools.append({
            "osm_id": f"way/{way.id}",
            "name": name,
            "lat": float(way.center_lat),
            "lon": float(way.center_lon),
            "board": _infer_board(way.tags),
            "school_type": _infer_type(way.tags),
            "tags": dict(way.tags),
        })
    return schools


def fetch_schools(force_refresh: bool = False) -> list[dict]:
    if not force_refresh and _cache_is_fresh(CACHE_FILE, CACHE_TTL_DAYS):
        print(f"Using cached school data from {CACHE_FILE}")
        with open(CACHE_FILE) as f:
            return json.load(f)

    print("Querying Overpass API for Bangalore schools...")
    api = overpy.Overpass()
    query = f"""
      [out:json][timeout:90];
      (
        node["amenity"="school"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
        way["amenity"="school"]({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
      );
      out body center;
    """

    for attempt in range(3):
        try:
            result = api.query(query)
            break
        except overpy.exception.OverPyException as e:
            if attempt == 2:
                raise
            print(f"Overpass error (attempt {attempt+1}): {e}. Retrying in 30s...")
            time.sleep(30)

    schools = _serialize_result(result)
    print(f"Found {len(schools)} schools")

    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with open(CACHE_FILE, "w") as f:
        json.dump(schools, f, indent=2)
    print(f"Cached to {CACHE_FILE}")

    return schools


def load_schools_into_db(schools: list[dict]):
    from src.db.queries import upsert_school
    for s in schools:
        upsert_school(
            osm_id=s["osm_id"],
            name=s["name"],
            lat=s["lat"],
            lon=s["lon"],
            board=s["board"],
            school_type=s["school_type"],
        )
    print(f"Upserted {len(schools)} schools into DB")
