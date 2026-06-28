"""
Rule-based bait listing detector.

A "bait listing" is posted by an agent pretending to be an owner, with the
real goal of harvesting contact requests (not actually renting the flat).
Common signals: same phone on many listings, "owner" self-declaration but
agent-level phone reuse, below-market prices, thin descriptions, no photos.

Returns a score 0.0–1.0. Anything >= 0.6 is flagged as likely bait.
"""

from typing import Optional

BAIT_THRESHOLD = 0.6

# (rule_name, weight)
RULES = [
    ("phone_reuse_very_high", 0.55),   # phone seen in >20 listings
    ("phone_reuse_high", 0.40),         # phone seen in >10 listings
    ("phone_reuse_medium", 0.25),       # phone seen in 5-10 listings
    ("owner_claim_contradicts_phone", 0.40),  # claims owner but phone reused >5×
    ("price_suspiciously_low", 0.30),   # price < 60% of locality median
    ("no_photos", 0.20),                # zero photos
    ("very_short_description", 0.15),   # < 30 words
    ("short_description", 0.10),        # < 80 words
    ("no_phone_provided", 0.10),        # hid phone entirely (can't verify)
]

RULE_DESCRIPTIONS = {
    "phone_reuse_very_high": "Phone number appears in 20+ listings (likely call center agent)",
    "phone_reuse_high": "Phone number appears in 10+ listings (likely agent)",
    "phone_reuse_medium": "Phone number appears in 5-10 listings (possible agent)",
    "owner_claim_contradicts_phone": "Claims to be owner but phone used in many listings",
    "price_suspiciously_low": "Price is more than 40% below area median (possible bait)",
    "no_photos": "No photos uploaded",
    "very_short_description": "Description under 30 words",
    "short_description": "Description under 80 words",
    "no_phone_provided": "No phone number available to verify",
}


def _word_count(text: Optional[str]) -> int:
    if not text:
        return 0
    return len(text.split())


def score_listing(
    listing: dict,
    phone_stats: dict[str, int],
    area_median_price: Optional[float] = None,
) -> tuple[float, list[str]]:
    """
    Returns (bait_score, [triggered_rule_names]).
    bait_score is capped at 1.0. Score >= 0.6 => flag as bait.
    """
    phone = listing.get("phone") or ""
    phone_count = phone_stats.get(phone, 0) if phone else 0
    seller_type = (listing.get("seller_type") or "").lower()
    price = listing.get("price")
    photo_count = listing.get("photo_count", 0) or 0
    description = listing.get("description", "") or ""

    triggered = []

    if phone:
        if phone_count > 20:
            triggered.append("phone_reuse_very_high")
        elif phone_count > 10:
            triggered.append("phone_reuse_high")
        elif phone_count > 5:
            triggered.append("phone_reuse_medium")

        if seller_type == "owner" and phone_count > 5:
            triggered.append("owner_claim_contradicts_phone")
    else:
        triggered.append("no_phone_provided")

    if area_median_price and price and price < area_median_price * 0.60:
        triggered.append("price_suspiciously_low")

    if photo_count == 0:
        triggered.append("no_photos")

    wc = _word_count(description)
    if wc < 30:
        triggered.append("very_short_description")
    elif wc < 80:
        triggered.append("short_description")

    rule_weights = dict(RULES)
    total = sum(rule_weights[r] for r in triggered)
    score = min(round(total, 3), 1.0)

    return score, triggered


def score_batch(
    listings: list[dict],
    phone_stats: dict[str, int],
    locality_medians: dict[str, Optional[float]],
) -> list[tuple[float, list[str]]]:
    results = []
    for listing in listings:
        locality = listing.get("locality", "")
        median = locality_medians.get(locality)
        results.append(score_listing(listing, phone_stats, median))
    return results


def is_bait(score: float) -> bool:
    return score >= BAIT_THRESHOLD


def explain(flags: list[str]) -> list[str]:
    return [RULE_DESCRIPTIONS.get(f, f) for f in flags]
