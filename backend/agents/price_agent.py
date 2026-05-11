from statistics import mean
from typing import Dict, List


class PriceAgent:
    CONDITION_FACTOR = {
        "Poor": 0.70,
        "Fair": 0.75,
        "Good": 0.80,
        "Excellent": 0.85,
        "New": 0.95,
    }

    def suggest_price(self, listing: Dict, similar_listings: List[Dict]) -> Dict:
        prices = [float(item.get("price", 0)) for item in similar_listings if item.get("price")]
        if not prices:
            prices = [float(listing.get("price", 0))]

        market_average = round(mean(prices), 2)
        condition = listing.get("condition", "Good")
        factor = self.CONDITION_FACTOR.get(condition, 0.95)
        base_price = min(float(listing.get("price", 0)) or market_average, market_average)
        suggested_bid = round(base_price * factor, 2)

        reason = (
            f"Market average for similar vehicles is {market_average}. "
            f"Using the lower baseline of original price and market average ({base_price}), "
            f"the suggested starting bid is {int(factor * 100)}% of that lower value."
        )

        return {
            "market_average": market_average,
            "suggested_bid": suggested_bid,
            "reason": reason,
            "comparable_count": len(prices),
        }
