"""
Phase 2: Logistic regression bait classifier.
Train after collecting 200+ human-labeled listings via `scripts/label_listings.py`.

Usage:
    from src.bait.model import BaitModel
    model = BaitModel()
    model.train(labeled_listings)        # list of dicts with 'human_label' key
    model.save()
    score = model.predict(listing, phone_stats, area_median)
"""

import json
import os
import pickle
from typing import Optional

import numpy as np

MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "bait_model.pkl")
MIN_CONFIDENCE = 0.6  # fall back to rules if model confidence < this


def _build_features(
    listing: dict,
    phone_stats: dict[str, int],
    area_median: Optional[float],
) -> list[float]:
    phone = listing.get("phone") or ""
    phone_count = phone_stats.get(phone, 0) if phone else 0
    price = listing.get("price") or 0
    median = area_median or 1
    description = listing.get("description") or ""

    return [
        float(phone_count),
        1.0 if (listing.get("seller_type") or "").lower() == "owner" else 0.0,
        float(price) / float(median) if median else 0.0,
        float(len(description.split())),
        float(listing.get("photo_count") or 0),
        1.0 if not phone else 0.0,
    ]

FEATURE_NAMES = [
    "phone_listing_count",
    "is_owner_self_declared",
    "price_ratio_to_median",
    "description_word_count",
    "photo_count",
    "no_phone",
]


class BaitModel:
    def __init__(self):
        self.model = None
        self._load_if_exists()

    def _load_if_exists(self):
        if os.path.exists(MODEL_PATH):
            with open(MODEL_PATH, "rb") as f:
                self.model = pickle.load(f)

    def is_ready(self) -> bool:
        return self.model is not None

    def train(self, labeled_listings: list[dict], phone_stats: dict[str, int],
              locality_medians: dict[str, Optional[float]]):
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler
        from sklearn.pipeline import Pipeline

        X, y = [], []
        for l in labeled_listings:
            if l.get("human_label") not in ("genuine", "bait"):
                continue
            median = locality_medians.get(l.get("locality", ""))
            X.append(_build_features(l, phone_stats, median))
            y.append(1 if l["human_label"] == "bait" else 0)

        if len(X) < 50:
            raise ValueError(f"Need at least 50 labeled examples, got {len(X)}")

        self.model = Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(class_weight="balanced", max_iter=1000)),
        ])
        self.model.fit(X, y)
        print(f"Trained on {len(X)} examples ({sum(y)} bait, {len(y)-sum(y)} genuine)")

    def save(self):
        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        with open(MODEL_PATH, "wb") as f:
            pickle.dump(self.model, f)
        print(f"Model saved to {MODEL_PATH}")

    def predict(
        self,
        listing: dict,
        phone_stats: dict[str, int],
        area_median: Optional[float],
    ) -> tuple[float, str]:
        """Returns (bait_probability, 'ml' or 'rules_fallback')."""
        if not self.is_ready():
            return None, "no_model"

        features = np.array([_build_features(listing, phone_stats, area_median)])
        prob = self.model.predict_proba(features)[0][1]  # P(bait)

        if max(self.model.predict_proba(features)[0]) < MIN_CONFIDENCE:
            return prob, "rules_fallback"

        return prob, "ml"
