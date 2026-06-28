import hashlib
import json
import os
import time
from typing import Optional

import httpx

CACHE_DIR = os.path.join(
    os.path.dirname(__file__), "..", "..", "data", "cache", "distances"
)
OSRM_BASE = "http://router.project-osrm.org"
REQUEST_DELAY = 0.5  # seconds between API calls to be respectful


def _cache_path(lat1: float, lon1: float, lat2: float, lon2: float) -> str:
    key = f"{round(lat1,6)},{round(lon1,6)}-{round(lat2,6)},{round(lon2,6)}"
    h = hashlib.md5(key.encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{h}.json")


def road_distance_km(
    origin_lat: float, origin_lon: float,
    dest_lat: float, dest_lon: float,
    mode: str = "driving",
) -> Optional[float]:
    """Return actual road distance in km using OSRM. Returns None if unreachable."""
    cache_file = _cache_path(origin_lat, origin_lon, dest_lat, dest_lon)

    if os.path.exists(cache_file):
        with open(cache_file) as f:
            return json.load(f).get("distance_km")

    url = (
        f"{OSRM_BASE}/route/v1/{mode}/"
        f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
        f"?overview=false&steps=false"
    )

    try:
        resp = httpx.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, Exception) as e:
        print(f"OSRM request failed: {e}")
        return None

    if data.get("code") != "Ok" or not data.get("routes"):
        return None

    distance_km = data["routes"][0]["distance"] / 1000.0

    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(cache_file, "w") as f:
        json.dump({
            "distance_km": distance_km,
            "duration_s": data["routes"][0]["duration"],
            "origin": [origin_lat, origin_lon],
            "dest": [dest_lat, dest_lon],
        }, f)

    return distance_km


def filter_by_road_distance(
    origin_lat: float,
    origin_lon: float,
    candidates: list[dict],  # each must have 'lat' and 'lon' keys
    max_km: float,
    delay: float = REQUEST_DELAY,
) -> list[dict]:
    """Filter candidates to those within max_km road distance. Adds 'road_km' key."""
    results = []
    for item in candidates:
        dist = road_distance_km(origin_lat, origin_lon, item["lat"], item["lon"])
        if dist is not None and dist <= max_km:
            results.append({**item, "road_km": round(dist, 2)})
            time.sleep(delay)
    return sorted(results, key=lambda x: x["road_km"])


def batch_distances(
    origin_lat: float,
    origin_lon: float,
    destinations: list[dict],
    delay: float = REQUEST_DELAY,
) -> list[dict]:
    """Compute road distance from one origin to many destinations. Adds 'road_km'."""
    results = []
    for dest in destinations:
        dist = road_distance_km(origin_lat, origin_lon, dest["lat"], dest["lon"])
        results.append({**dest, "road_km": round(dist, 2) if dist is not None else None})
        time.sleep(delay)
    return results
