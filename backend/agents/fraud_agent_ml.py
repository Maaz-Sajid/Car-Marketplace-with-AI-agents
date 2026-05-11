"""
fraud_agent_ml.py — ML-Powered Fraud Detection Agent
===================================================
Uses a trained XGBoost model (fraud_model.pkl) as primary scorer.
Falls back to rule-based scoring if model is unavailable.

Place fraud_model.pkl in:  backend/models/fraud_model.pkl
"""

import re
import datetime
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, List, Tuple

try:
    import joblib
    HAS_JOBLIB = True
except ImportError:
    joblib = None
    HAS_JOBLIB = False

try:
    from sklearn.ensemble import RandomForestClassifier
    from xgboost import XGBClassifier
    HAS_ML_LIBS = True
except ImportError:
    RandomForestClassifier = None
    XGBClassifier = None
    HAS_ML_LIBS = False

# ── Paths ──────────────────────────────────────────────────
MODELS_DIR       = Path(__file__).parent.parent / "models"
XGB_MODEL_PATH   = MODELS_DIR / "xgb_model.json"
META_PATH        = MODELS_DIR / "fraud_metadata.json"
RF_MODEL_PATH    = MODELS_DIR / "rf_model.pkl"

_model_artifacts = None

def _load_model():
    global _model_artifacts
    if _model_artifacts is not None:
        return _model_artifacts

    if not XGB_MODEL_PATH.exists() or not META_PATH.exists():
        print("[FraudAgent] Model files not found — using rule-based fallback")
        return None

    try:
        import joblib
        import json
        from xgboost import XGBClassifier

        # Load XGBoost from JSON — completely version-safe
        xgb = XGBClassifier()
        xgb.load_model(str(XGB_MODEL_PATH))

        # Load metadata with proper encoding
        with open(META_PATH, 'r', encoding='utf-8') as f:
            meta = json.load(f)

        # Load RF if available
        rf = None
        if RF_MODEL_PATH.exists():
            try:
                rf = joblib.load(RF_MODEL_PATH)
            except Exception as e:
                print(f"[FraudAgent] RF load failed (non-fatal): {e}")

        _model_artifacts = {
            'xgb_model':    xgb,
            'rf_model':     rf,   # may be None — handled in _ml_score
            'feature_cols': meta['feature_cols'],
            'threshold':    meta['threshold'],
        }

        print("[FraudAgent] ML model loaded successfully (JSON format)")
        return _model_artifacts

    except Exception as e:
        print(f"[FraudAgent] Model load error: {e} — using rule-based fallback")
        return None


CURRENT_YEAR = datetime.datetime.now().year

SUSPICIOUS_WORDS = [
    "urgent sale", "no documents", "call only", "cash only",
    "as is", "no papers", "overseas", "leaving country", "asap",
    "today only", "no time wasters", "below market", "whatsapp only",
    "no calls", "no registration", "stolen", "documents can be arranged",
    "final price", "family emergency"
]

BASE_PRICES = {
    'toyota': 2800000, 'honda': 3200000, 'suzuki': 1600000,
    'hyundai': 3500000, 'kia': 3800000, 'nissan': 2500000,
    'mitsubishi': 3000000, 'daihatsu': 1400000,
    'mercedes-benz': 8000000, 'bmw': 9000000, 'audi': 8500000,
    'changan': 2600000, 'mg': 4500000, 'haval': 5000000,
}

REQUIRED_FIELDS = ["company", "model", "year", "price", "mileage",
                   "fuel_type", "transmission", "condition"]

FRAUD_THRESHOLD_SCORE = 50
ML_FRAUD_THRESHOLD    = 0.50

LISTINGS_PATH = Path(__file__).parent.parent / "data" / "listings.csv"
FRAUD_PATH    = Path(__file__).parent.parent / "data" / "fraud_listings.csv"


def _safe_float(val, default=0.0):
    try: return float(val)
    except: return default

def _safe_int(val, default=0):
    try: return int(val)
    except: return default


def _engineer_features_single(listing: Dict, listings_df: pd.DataFrame) -> Dict:
    company    = str(listing.get('company', '')).lower()
    model_name = str(listing.get('model', '')).lower()
    price      = _safe_float(listing.get('price', 0))
    mileage    = _safe_float(listing.get('mileage', 0))
    year       = _safe_int(listing.get('year', 2000))
    engine     = _safe_float(listing.get('engine_capacity', 1300))
    cond       = str(listing.get('condition', 'Good'))
    fuel       = str(listing.get('fuel_type', 'Petrol'))
    trans      = str(listing.get('transmission', 'Manual'))
    city       = str(listing.get('registered_city', ''))
    color      = str(listing.get('color', ''))
    phone      = str(listing.get('seller_phone', ''))
    desc       = str(listing.get('description', '')).lower()

    age = CURRENT_YEAR - year

    if not listings_df.empty:
        listings_df = listings_df.copy()
        listings_df['price'] = pd.to_numeric(listings_df['price'], errors='coerce')
        make_mask  = listings_df['company'].str.lower() == company
        model_mask = listings_df['model'].str.lower() == model_name
        make_avg   = listings_df.loc[make_mask, 'price'].mean()
        model_avg  = listings_df.loc[make_mask & model_mask, 'price'].mean()
    else:
        make_avg = model_avg = float('nan')

    if pd.isna(make_avg)  or make_avg  == 0: make_avg  = BASE_PRICES.get(company, 3000000)
    if pd.isna(model_avg) or model_avg == 0: model_avg = make_avg

    price_ratio_make  = price / (make_avg + 1)
    price_ratio_model = price / (model_avg + 1)
    mileage_ratio     = mileage / (age * 13000 + 1)
    sus_count         = sum(1 for w in SUSPICIOUS_WORDS if w in desc)

    fuel_enc  = ['Petrol','Diesel','Hybrid','Electric'].index(fuel)   if fuel  in ['Petrol','Diesel','Hybrid','Electric'] else 0
    trans_enc = ['Manual','Automatic'].index(trans)                   if trans in ['Manual','Automatic']                   else 0
    cond_enc  = ['New','Excellent','Good','Fair','Poor'].index(cond)  if cond  in ['New','Excellent','Good','Fair','Poor']  else 2
    city_enc  = hash(city)  % 20
    color_enc = hash(color) % 15

    return {
        'age': age, 'log_price': np.log1p(price), 'log_mileage': np.log1p(mileage),
        'price_per_year': price / (age + 1),
        'price_ratio_make': price_ratio_make, 'price_ratio_model': price_ratio_model,
        'mileage_ratio': mileage_ratio,
        'mileage_anomaly': int((age > 5 and mileage < 3000) or mileage > 400000),
        'price_below_50pct': int(price_ratio_model < 0.50),
        'price_below_65pct': int(price_ratio_model < 0.65),
        'price_below_75pct': int(price_ratio_model < 0.75),
        'price_above_150pct': int(price_ratio_model > 1.50),
        'price_too_low_abs': int(price < 200000),
        'price_suspiciously_high': int(price > 15000000),
        'desc_len': len(desc), 'desc_word_count': len(desc.split()),
        'desc_has_suspicious': int(sus_count > 0),
        'desc_suspicious_count': sus_count,
        'desc_too_short': int(len(desc.strip()) < 20),
        'phone_valid': int(bool(re.match(r'^03\d{9}$', phone))),
        'year_invalid': int(year < 1990 or year > CURRENT_YEAR),
        'year_too_old': int(age > 20),
        'fuel_type_enc': fuel_enc, 'transmission_enc': trans_enc,
        'condition_enc': cond_enc, 'registered_city_enc': city_enc,
        'color_enc': color_enc,
        'condition_price_mismatch': int(cond == 'Fair' and price > 2000000),
        'engine_capacity': engine,
    }


def _generate_ml_reasons(feats: Dict, prob: float, listing: Dict) -> List[str]:
    reasons = []
    if feats['price_below_50pct']:
        reasons.append("Price is less than 50% of comparable market listings")
    elif feats['price_below_65pct']:
        reasons.append("Price is significantly below market average (< 65%)")
    elif feats['price_below_75pct']:
        reasons.append("Price is somewhat below market average (< 75%)")
    if feats['desc_has_suspicious']:
        found = [w for w in SUSPICIOUS_WORDS if w in str(listing.get('description', '')).lower()]
        reasons.append(f"Suspicious phrase(s) detected: {', '.join(found[:3])}")
    if feats['mileage_anomaly']:
        mileage = _safe_float(listing.get('mileage', 0))
        age     = feats['age']
        if mileage < 3000 and age > 5:
            reasons.append(f"Suspiciously low mileage ({mileage:.0f} km) for {age}-year-old vehicle")
        else:
            reasons.append(f"Unrealistically high mileage ({mileage:.0f} km)")
    if feats['desc_too_short']:
        reasons.append("Description is too short or missing")
    if not feats['phone_valid']:
        reasons.append("Phone number format invalid (expected 03XXXXXXXXX)")
    if feats['year_invalid']:
        reasons.append(f"Year {listing.get('year')} is outside valid range (1990-{CURRENT_YEAR})")
    if feats['condition_price_mismatch']:
        reasons.append("High price claimed for 'Fair' condition vehicle")
    if feats['price_too_low_abs']:
        reasons.append("Absolute price is unrealistically low")
    if not reasons and prob > 0.40:
        reasons.append("Unusual combination of features detected by ML model")
    return reasons


def _ml_score(listing: Dict):
    if not HAS_ML_LIBS:
        print("[FraudAgent] ML libraries not available — using rule-based fallback")
        return None, None, [], None
    artifacts = _load_model()
    if artifacts is None:
        return None, None, [], None
    try:
        try:
            listings_df = pd.read_csv(LISTINGS_PATH)
        except Exception:
            listings_df = pd.DataFrame()

        feature_dict = _engineer_features_single(listing, listings_df)
        feature_cols = artifacts['feature_cols']
        X = pd.DataFrame([feature_dict])[feature_cols]

        xgb      = artifacts['xgb_model']
        rf       = artifacts['rf_model']

        prob_xgb = float(xgb.predict_proba(X)[0][1])

        # Use RF only if it loaded successfully
        if rf is not None:
            try:
                prob_rf  = float(rf.predict_proba(X)[0][1])
                prob     = 0.65 * prob_xgb + 0.35 * prob_rf  # ensemble
            except Exception:
                prob = prob_xgb  # XGBoost alone if RF fails
        else:
            prob = prob_xgb

        threshold = 0.95  # Conservative threshold - only flag very suspicious listings
        score_100 = round(prob * 100, 1)
        reasons   = _generate_ml_reasons(feature_dict, prob, listing)
        return prob, score_100, reasons, threshold

    except Exception as e:
        print(f"[FraudAgent] ML scoring error: {e}")
        return None, None, [], None


def _rule_based_score(listing: Dict) -> Tuple[float, List[str]]:
    score = 0.0
    reasons = []
    missing = [f for f in REQUIRED_FIELDS if not listing.get(f)]
    if missing:
        penalty = len(missing) * 8
        score += penalty
        reasons.append(f"Missing key fields: {', '.join(missing)} (+{penalty})")
    try:
        price   = float(listing.get('price', 0))
        year    = int(listing.get('year', CURRENT_YEAR))
        mileage = float(listing.get('mileage', 0))
    except Exception:
        score += 20
        reasons.append("Invalid numeric values (+20)")
        return min(score, 100), reasons

    if year < 1990 or year > CURRENT_YEAR:
        score += 20
        reasons.append(f"Year {year} out of valid range (+20)")
    if price <= 0:
        score += 30
        reasons.append("Price must be positive (+30)")
    if mileage < 0:
        score += 15
        reasons.append("Negative mileage (+15)")
    try:
        df = pd.read_csv(LISTINGS_PATH)
        df['price'] = pd.to_numeric(df['price'], errors='coerce')
        company = str(listing.get('company', '')).lower()
        model   = str(listing.get('model', '')).lower()
        similar = df[(df['company'].str.lower() == company) & (df['model'].str.lower() == model)]
        if not similar.empty:
            avg   = similar['price'].mean()
            ratio = price / avg
            if ratio < 0.50:
                score += 40; reasons.append(f"Price >50% below market avg of PKR {avg:,.0f} (+40)")
            elif ratio < 0.65:
                score += 25; reasons.append("Price significantly below comparable listings (+25)")
            elif ratio < 0.75:
                score += 15; reasons.append("Price somewhat below comparable listings (+15)")
    except Exception:
        pass
    desc  = str(listing.get('description', '')).lower()
    found = [w for w in SUSPICIOUS_WORDS if w in desc]
    if found:
        penalty = min(len(found) * 15, 40)
        score += penalty
        reasons.append(f"Suspicious phrases: {', '.join(found)} (+{penalty})")
    age = CURRENT_YEAR - year
    if age > 5 and mileage < 3000:
        score += 20; reasons.append(f"Very low mileage ({mileage}) for {age}-year-old car (+20)")
    if len(desc.strip()) < 20:
        score += 10; reasons.append("Very short description (+10)")
    phone = str(listing.get('seller_phone', ''))
    if phone and not re.match(r'^03\d{9}$', phone):
        score += 10; reasons.append("Invalid phone format (+10)")
    return min(round(score, 1), 100), reasons


def run_fraud_check(listing: Dict) -> Dict:
    """Main entry point. ML model first, rule-based fallback."""
    prob, score_100, reasons, threshold = _ml_score(listing)

    if prob is not None:
        threshold_score = threshold * 100
        is_fraud = score_100 > threshold_score
        return {
            "fraud_score":        score_100,
            "fraud_reasons":      reasons,
            "is_fraud":           is_fraud,
            "threshold":          round(threshold_score, 1),
            "verdict":            "SUSPICIOUS" if is_fraud else "CLEAN",
            "method":             "ml",
            "fraud_probability":  round(prob, 4),
        }

    score, reasons = _rule_based_score(listing)
    is_fraud = score > FRAUD_THRESHOLD_SCORE
    return {
        "fraud_score":        score,
        "fraud_reasons":      reasons,
        "is_fraud":           is_fraud,
        "threshold":          FRAUD_THRESHOLD_SCORE,
        "verdict":            "SUSPICIOUS" if is_fraud else "CLEAN",
        "method":             "rules",
        "fraud_probability":  None,
    }


def save_fraud_listing(listing: Dict, fraud_result: Dict):
    try:
        df = pd.read_csv(FRAUD_PATH)
    except Exception:
        df = pd.DataFrame(columns=[
            "listing_id","user_id","seller_email","fraud_score",
            "fraud_reason","company","model","year","price",
            "description","detected_at"
        ])
    new_row = {
        "listing_id":   listing.get("listing_id", ""),
        "user_id":      listing.get("user_id", ""),
        "seller_email": listing.get("seller_email", ""),
        "fraud_score":  fraud_result["fraud_score"],
        "fraud_reason": " | ".join(fraud_result["fraud_reasons"]),
        "company":      listing.get("company", ""),
        "model":        listing.get("model", ""),
        "year":         listing.get("year", ""),
        "price":        listing.get("price", ""),
        "description":  listing.get("description", ""),
        "detected_at":  datetime.datetime.now().isoformat(),
    }
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
    df.to_csv(FRAUD_PATH, index=False)