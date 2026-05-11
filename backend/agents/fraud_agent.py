import datetime
from typing import Dict, List


class FraudAgent:
    SUSPICIOUS_WORDS = ["urgent sale", "no documents", "call only", "cash only", "as is", "final price"]
    REQUIRED_FIELDS = ["company", "model", "year", "price", "mileage"]

    def score_listing(self, listing: Dict, existing_listings: List[Dict]) -> Dict:
        score = 0
        reasons: List[str] = []
        current_year = datetime.datetime.now().year

        missing_fields = [field for field in self.REQUIRED_FIELDS if not listing.get(field)]
        if missing_fields:
            score += 15
            reasons.append(f"Missing required fields: {', '.join(missing_fields)}")

        try:
            price = float(listing.get("price", 0))
            year = int(listing.get("year", 0))
            mileage = float(listing.get("mileage", 0))
        except Exception:
            score += 20
            reasons.append("Invalid numeric values in price, year, or mileage")
            return {"score": min(score, 100), "reasons": reasons}

        if year < 1990 or year > current_year:
            score += 20
            reasons.append("Vehicle year is outside realistic range")

        if price <= 0:
            score += 30
            reasons.append("Price must be positive")

        if mileage < 0:
            score += 20
            reasons.append("Mileage cannot be negative")

        similar = [item for item in existing_listings if item.get("company", "").lower() == listing.get("company", "").lower() and item.get("model", "").lower() == listing.get("model", "").lower()]
        if similar:
            avg_price = sum(float(item["price"]) for item in similar) / len(similar)
            if price < avg_price * 0.5:
                score += 40
                reasons.append("Price is less than 50% of similar market listings")
            elif price < avg_price * 0.7:
                score += 20
                reasons.append("Price is significantly lower than comparable vehicles")
        else:
            if price < 1000:
                score += 15
                reasons.append("Low price for a car without comparable history")

        description = (listing.get("description") or "").lower()
        for keyword in self.SUSPICIOUS_WORDS:
            if keyword in description:
                score += 20
                reasons.append(f"Suspicious phrase found: '{keyword}'")

        if listing.get("condition") == "Fair" and price > 30000:
            score += 10
            reasons.append("High price for a fair-condition vehicle")

        if not reasons:
            reasons.append("No obvious fraud signals detected")

        return {"score": min(score, 100), "reasons": reasons}
