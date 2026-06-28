"""
NoBroker Playwright scraper for Bangalore buy and rental listings.

NoBroker is a JS-rendered React app. Phone numbers are hidden behind a
"Contact Owner" button — we click it and extract the revealed number.

Supports listing_type='buy' (default) and listing_type='rent'.

Run this via: scripts/scrape_listings.py
"""

import json
import os
import random
import re
import time
from datetime import datetime
from typing import Optional

from bs4 import BeautifulSoup

LISTINGS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "listings")

LOCALITY_SLUGS = {
    "koramangala": "Koramangala",
    "indiranagar": "Indiranagar",
    "hsr layout": "HSR-Layout",
    "whitefield": "Whitefield",
    "electronic city": "Electronic-City",
    "jp nagar": "JP-Nagar",
    "marathahalli": "Marathahalli",
    "btm layout": "BTM-Layout",
    "bellandur": "Bellandur",
    "sarjapur road": "Sarjapur-Road",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]


def _build_url(
    locality: str,
    listing_type: str = "buy",
    bhk: Optional[int] = None,
    max_price: Optional[int] = None,
) -> str:
    slug = LOCALITY_SLUGS.get(locality.lower(), locality.replace(" ", "-"))
    # NoBroker uses 'sale' in URL for buy listings, 'rental' for rent
    url_type = "sale" if listing_type == "buy" else "rental"
    url = f"https://www.nobroker.in/property/{url_type}/flat/bengaluru/{slug}/"
    params = []
    if bhk:
        params.append(f"bedroom={bhk}BHK")
    if max_price:
        params.append(f"budget=0-{max_price}")
    if params:
        url += "?" + "&".join(params)
    return url


def _extract_price(text: str) -> Optional[int]:
    text = text.replace(",", "").replace("₹", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)\s*([kKlL]?)", text)
    if not match:
        return None
    val = float(match.group(1))
    suffix = match.group(2).lower()
    if suffix == "k":
        val *= 1000
    elif suffix == "l":
        val *= 100000
    return int(val)


def _extract_sqft(text: str) -> Optional[int]:
    match = re.search(r"(\d+)\s*(?:sq\.?\s*ft|sqft)", text, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _extract_bhk(text: str) -> Optional[int]:
    match = re.search(r"(\d)\s*BHK", text, re.IGNORECASE)
    return int(match.group(1)) if match else None


def _parse_listing_card(card_html: str, locality: str, listing_type: str = "buy") -> Optional[dict]:
    soup = BeautifulSoup(card_html, "lxml")

    name_el = soup.select_one("[class*='title'], [class*='property-name'], h2, h3")
    price_el = soup.select_one("[class*='price'], [class*='rent']")
    desc_el = soup.select_one("[class*='desc'], [class*='detail'], p")
    seller_el = soup.select_one("[class*='owner'], [class*='seller'], [class*='contact']")
    img_els = soup.select("img")

    external_id = None
    link_el = soup.select_one("a[href*='/property/']")
    if link_el and link_el.get("href"):
        href = link_el["href"]
        id_match = re.search(r"/property/([^/]+)", href)
        if id_match:
            external_id = id_match.group(1)

    price_text = price_el.get_text(strip=True) if price_el else ""
    full_text = soup.get_text(" ", strip=True)

    return {
        "platform": "nobroker",
        "external_id": external_id,
        "listing_type": listing_type,
        "locality": locality,
        "price": _extract_price(price_text) or _extract_price(full_text),
        "bhk": _extract_bhk(full_text),
        "sqft": _extract_sqft(full_text),
        "lat": None,
        "lon": None,
        "description": desc_el.get_text(strip=True) if desc_el else "",
        "seller_name": seller_el.get_text(strip=True) if seller_el else "",
        "seller_type": "owner" if "owner" in full_text.lower() else "unknown",
        "phone": None,
        "photo_count": len(img_els),
        "posted_date": None,
        "listing_url": f"https://www.nobroker.in{link_el['href']}" if link_el and link_el.get("href") else None,
        "scraped_at": datetime.utcnow().isoformat(),
    }


def scrape_nobroker(
    locality: str,
    listing_type: str = "buy",
    bhk: Optional[int] = None,
    max_price: Optional[int] = None,
    max_listings: int = 50,
    headless: bool = True,
) -> list[dict]:
    """
    listing_type: 'buy' (default) or 'rent'
    """
    if listing_type not in ("buy", "rent"):
        raise ValueError("listing_type must be 'buy' or 'rent'")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ImportError("Install playwright: pip install playwright && playwright install chromium")

    url = _build_url(locality, listing_type, bhk, max_price)
    print(f"Scraping NoBroker: {url}")

    listings = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        # Block images/fonts to speed up
        page.route("**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf}", lambda r: r.abort())

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            time.sleep(random.uniform(2, 4))

            # Scroll to load more listings
            for _ in range(5):
                page.keyboard.press("End")
                time.sleep(random.uniform(1, 2))

            html = page.content()
            soup = BeautifulSoup(html, "lxml")

            # NoBroker listing cards use various class patterns
            cards = (
                soup.select("[class*='PropertyCard']") or
                soup.select("[class*='property-card']") or
                soup.select("[class*='listing-card']") or
                soup.select("article") or
                soup.select("[data-testid*='property']")
            )

            print(f"Found {len(cards)} listing cards on page")

            for card in cards[:max_listings]:
                listing = _parse_listing_card(str(card), locality, listing_type)
                if listing and listing.get("price"):
                    listings.append(listing)

            # Try to extract phone numbers by clicking contact buttons
            contact_buttons = page.locator("button:has-text('Contact'), button:has-text('Get Phone')").all()
            print(f"Found {len(contact_buttons)} contact buttons")

            for i, btn in enumerate(contact_buttons[:min(len(listings), max_listings)]):
                try:
                    btn.scroll_into_view_if_needed()
                    btn.click()
                    time.sleep(random.uniform(1.5, 3))

                    # Phone number often appears in a modal or inline
                    page_text = page.content()
                    phone_match = re.search(
                        r"(?:^|\D)(\+?91[-\s]?)?([6-9]\d{9})(?:\D|$)",
                        page_text
                    )
                    if phone_match and i < len(listings):
                        listings[i]["phone"] = phone_match.group(2)

                    # Close modal if present
                    close_btn = page.locator("[class*='close'], [aria-label='close']").first
                    if close_btn.is_visible():
                        close_btn.click()
                        time.sleep(0.5)

                except Exception as e:
                    print(f"Could not extract phone for listing {i}: {e}")

        except Exception as e:
            print(f"Scraping error: {e}")
        finally:
            browser.close()

    print(f"Scraped {len(listings)} listings from {locality}")
    return listings


def save_raw_listings(listings: list[dict], locality: str):
    os.makedirs(LISTINGS_DIR, exist_ok=True)
    date_str = datetime.utcnow().strftime("%Y%m%d")
    safe_locality = locality.lower().replace(" ", "_")
    path = os.path.join(LISTINGS_DIR, f"nobroker_{date_str}_{safe_locality}.json")
    with open(path, "w") as f:
        json.dump(listings, f, indent=2)
    print(f"Saved raw listings to {path}")
    return path
