# bangalore-school-flat-finder

Find flats to **buy or rent** in Bangalore near good schools, with real road distance (not straight-line) and automatic detection of agent bait listings. Buy listings are shown first by preference.

## What it does

1. **School Finder** — pulls all Bangalore schools from OpenStreetMap (free, no API key)
2. **Road Distance** — uses OSRM to calculate actual driving distance, not straight-line
3. **Listing Scraper** — scrapes NoBroker rental listings for a given locality
4. **Bait Detector** — scores each listing for likelihood of being an agent bait post

## Quick Start

```bash
pip install -r requirements.txt
playwright install chromium

# 1. Fetch all Bangalore schools (cached for 30 days)
python3 scripts/fetch_schools.py

# 2. Scrape buy listings (default) or rentals
python3 scripts/scrape_listings.py --locality "Koramangala" --type buy --bhk 2
python3 scripts/scrape_listings.py --locality "Koramangala" --type rent --max-price 30000

# 3. Score all listings for bait
python3 scripts/score_listings.py

# 4. Search — find flats within 3km road distance of a school
python3 scripts/search.py --list-schools                           # find your school's ID
python3 scripts/search.py --school-id 5 --max-km 3 --type buy     # buy listings (default)
python3 scripts/search.py --school-id 5 --max-km 3 --type rent    # rentals only
python3 scripts/search.py --school-id 5 --max-km 3 --type all     # both together
```

## How Bait Detection Works

Bait listings are posted by agents pretending to be owners, primarily to collect contact requests. Signals we detect:

| Signal | Weight |
|--------|--------|
| Same phone on 20+ listings | 0.55 |
| Same phone on 10+ listings | 0.40 |
| Claims "owner" but phone reused 5+× | 0.40 |
| Price >40% below area median | 0.30 |
| No photos | 0.20 |
| Very short description (<30 words) | 0.15 |

Score ≥ 0.6 = flagged as likely bait.

Phase 2 will add a logistic regression classifier trained on your manually labeled data.

## Project Structure

```
src/
  schools/    — Overpass API + cache
  distance/   — OSRM road distance + cache
  scrapers/   — NoBroker Playwright scraper
  bait/       — Rule-based scorer + Phase 2 ML model
  db/         — SQLite schema and queries
scripts/
  fetch_schools.py
  scrape_listings.py
  score_listings.py
  search.py
data/           — gitignored: db, cache, raw listings
```

## Tech Stack

All free, no cloud infra needed for MVP:

- Python 3.11 + sqlite3 (no server)
- [overpy](https://github.com/DinoTools/python-overpy) for OpenStreetMap data
- [OSRM public API](http://router.project-osrm.org) for road distances
- [Playwright](https://playwright.dev/python/) for scraping JS-rendered pages
- scikit-learn for Phase 2 bait classifier
