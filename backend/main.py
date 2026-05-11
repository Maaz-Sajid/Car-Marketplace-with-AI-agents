import os
import re
import uuid
import json
import threading
import datetime
from typing import Optional, List, Dict
from urllib.parse import quote_plus
import math
import numpy as np

import pandas as pd
import bcrypt
import requests
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from jose import JWTError, jwt

from agents.fraud_agent_ml import run_fraud_check, save_fraud_listing
from agents.recommendation_agent import RecommendationAgent
from agents.price_agent import PriceAgent
from agents.ollama_client import OllamaClient

try:
    import chromadb
    from chromadb.config import Settings
except ImportError:
    chromadb = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
USERS_CSV = os.path.join(DATA_DIR, "users.csv")
LISTINGS_CSV = os.path.join(DATA_DIR, "listings.csv")
FRAUD_CSV = os.path.join(DATA_DIR, "fraud_listings.csv")
CHROMA_DIR = os.path.join(BASE_DIR, ".chromadb")

SECRET_KEY = os.getenv("APP_SECRET_KEY", "supersecretkey123")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440

EMAIL_REGEX = re.compile(r"^.+@[\w\.-]+\.\w+$")
PHONE_REGEX = re.compile(r"^03\d{9}$")
PASSWORD_REGEX = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{6,}$")

lock = threading.Lock()
app = FastAPI(title="Car Marketplace AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

fraud_agent = None
ollama_client = OllamaClient()
chroma_client = None
chroma_collection = None
recommendation_agent = None
price_agent = None

car_query_api = "https://www.carqueryapi.com/api/0.3/"


@app.get("/health")
def health_check():
    """Health check endpoint for backend availability."""
    return {"status": "ok", "message": "Backend is running"}


def create_csv_file(path: str, headers: List[str]):
    if not os.path.exists(path):
        df = pd.DataFrame(columns=headers)
        df.to_csv(path, index=False)


def initialize_storage():
    create_csv_file(USERS_CSV, [
        "user_id", "name", "email", "phone", "password_hash", "created_at"
    ])
    create_csv_file(LISTINGS_CSV, [
        "listing_id", "user_id", "seller_name", "seller_email", "seller_phone",
        "company", "model", "variant", "year", "mileage", "fuel_type",
        "transmission", "engine_capacity", "color", "condition",
        "registered_city", "price", "description", "posted_at"
    ])
    create_csv_file(FRAUD_CSV, [
        "listing_id", "user_id", "seller_email", "fraud_score", "fraud_reason",
        "company", "model", "year", "price", "description", "detected_at"
    ])


def initialize_chroma():
    global chroma_client, chroma_collection, recommendation_agent, price_agent
    if chromadb is None:
        print("ChromaDB is not installed. Recommendation and price agents will use fallback logic.")
        chroma_client = None
        chroma_collection = None
        recommendation_agent = RecommendationAgent(None, ollama_client)
        price_agent = PriceAgent()
        return

    try:
        settings = Settings(is_persistent=True, persist_directory=CHROMA_DIR)
        chroma_client = chromadb.Client(settings)
        chroma_collection = chroma_client.get_or_create_collection(name="car_listings")
        recommendation_agent = RecommendationAgent(chroma_collection, ollama_client)
        price_agent = PriceAgent()
        sync_listings_to_chroma()
    except Exception as exc:
        print("ChromaDB startup failed, falling back to non-vector search mode:", exc)
        chroma_client = None
        chroma_collection = None
        recommendation_agent = RecommendationAgent(None, ollama_client)
        price_agent = PriceAgent()


def read_csv(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame()
    df = pd.read_csv(path, dtype=str)
    # Replace all NaN values with empty strings
    df = df.fillna("")
    return df


def safe_float(value):
    try:
        return float(value)
    except Exception:
        return 0.0


def get_user_by_email(email: str) -> Optional[Dict]:
    df = read_csv(USERS_CSV)
    row = df.loc[df["email"].str.lower() == email.lower()]
    if row.empty:
        return None
    return row.iloc[0].to_dict()


def get_user_by_id(user_id: str) -> Optional[Dict]:
    df = read_csv(USERS_CSV)
    row = df.loc[df["user_id"] == user_id]
    if row.empty:
        return None
    return row.iloc[0].to_dict()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(data: dict, expires_delta: Optional[datetime.timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.datetime.utcnow() + (expires_delta or datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def validate_email(email: str):
    return bool(EMAIL_REGEX.match(email))


def validate_phone(phone: str):
    return bool(PHONE_REGEX.match(phone))


def validate_password(password: str):
    return bool(PASSWORD_REGEX.match(password))


def validate_car_fields(listing: dict):
    if not listing.get("company") or not listing.get("model"):
        raise HTTPException(status_code=400, detail="company and model are required")
    year = int(listing.get("year", 0))
    price = float(listing.get("price", 0))
    mileage = float(listing.get("mileage", 0))
    current_year = datetime.datetime.now().year
    if year < 1990 or year > current_year:
        raise HTTPException(status_code=400, detail=f"year must be between 1990 and {current_year}")
    if price <= 0:
        raise HTTPException(status_code=400, detail="price must be greater than 0")
    if mileage < 0:
        raise HTTPException(status_code=400, detail="mileage must be 0 or greater")
    if listing.get("fuel_type") not in ["Petrol", "Diesel", "Hybrid", "Electric"]:
        raise HTTPException(status_code=400, detail="fuel_type must be Petrol, Diesel, Hybrid, or Electric")
    if listing.get("transmission") not in ["Manual", "Automatic"]:
        raise HTTPException(status_code=400, detail="transmission must be Manual or Automatic")
    if listing.get("condition") not in ["New", "Excellent", "Good", "Fair", "Poor"]:
        raise HTTPException(status_code=400, detail="condition must be New, Excellent, Good, Fair, or Poor")


def remove_listing_from_chroma(listing_id: str):
    if chroma_collection is None:
        return
    try:
        chroma_collection.delete(ids=[listing_id])
    except Exception:
        pass


def update_listing_in_chroma(listing: dict):
    if chroma_collection is None:
        return
    try:
        remove_listing_from_chroma(listing["listing_id"])
        document = create_listing_document(listing)
        embedding = ollama_client.embed(document)
        chroma_collection.add(
            ids=[listing["listing_id"]],
            metadatas=[{
                "listing_id": listing["listing_id"],
                "company": listing["company"],
                "model": listing["model"],
                "year": str(listing["year"]),
                "price": str(listing["price"]),
                "condition": listing["condition"],
                "seller_name": listing["seller_name"]
            }],
            documents=[document],
            embeddings=[embedding]
        )
    except Exception:
        pass


def validate_car_query(company: str, model: str) -> bool:
    try:
        response = requests.get(car_query_api, params={"cmd": "getModels", "make": company}, timeout=10, verify=False)
        if response.status_code != 200:
            return False
        data = response.json()
        models = [item.get("model_name", "") for item in data.get("Models", [])]
        return any(model.lower() == candidate.lower() for candidate in models)
    except Exception:
        return False


def sync_listings_to_chroma():
    if chroma_collection is None:
        return
    existing = chroma_collection.count()
    listings_df = read_csv(LISTINGS_CSV)
    if listings_df.empty:
        return
    if existing >= len(listings_df):
        return
    embeddings = []
    ids = []
    metadatas = []
    documents = []
    for _, row in listings_df.iterrows():
        listing = row.to_dict()
        doc = create_listing_document(listing)
        embedding = ollama_client.embed(doc)
        ids.append(str(listing["listing_id"]))
        documents.append(doc)
        metadatas.append({
            "listing_id": listing["listing_id"],
            "company": listing["company"],
            "model": listing["model"],
            "year": listing["year"],
            "price": listing["price"],
            "condition": listing["condition"],
            "seller_name": listing["seller_name"],
        })
        embeddings.append(embedding)
    chroma_collection.add(ids=ids, metadatas=metadatas, documents=documents, embeddings=embeddings)


def create_listing_document(listing: dict) -> str:
    parts = [
        listing.get("company", ""),
        listing.get("model", ""),
        listing.get("variant", ""),
        str(listing.get("year", "")),
        str(listing.get("mileage", "")),
        listing.get("fuel_type", ""),
        listing.get("transmission", ""),
        listing.get("condition", ""),
        listing.get("registered_city", ""),
        listing.get("description", ""),
    ]
    return " | ".join([part for part in parts if part])


def get_all_listings():
    try:
        df = read_csv(LISTINGS_CSV)
        if df.empty:
            print("Listings CSV is empty")
            return []
        records = df.to_dict(orient="records")
        valid_records = []
        for i, record in enumerate(records):
            try:
                # Convert types with safe defaults for empty strings
                price_val = record.get("price", "").strip()
                year_val = record.get("year", "").strip()
                mileage_val = record.get("mileage", "").strip()
                
                record["price"] = float(price_val) if price_val else 0.0
                record["year"] = int(float(year_val)) if year_val else 2020
                record["mileage"] = float(mileage_val) if mileage_val else 0.0
                
                # Ensure company and model are strings
                record["company"] = str(record.get("company", "Unknown")).strip() or "Unknown"
                record["model"] = str(record.get("model", "Unknown")).strip() or "Unknown"
                record["variant"] = str(record.get("variant", "")).strip()
                record["engine_capacity"] = str(record.get("engine_capacity", "")).strip()
                record["color"] = str(record.get("color", "")).strip()
                record["registered_city"] = str(record.get("registered_city", "")).strip()
                record["condition"] = str(record.get("condition", "Good")).strip() or "Good"
                record["description"] = str(record.get("description", "")).strip()
                record["seller_name"] = str(record.get("seller_name", "Unknown")).strip() or "Unknown"
                record["seller_email"] = str(record.get("seller_email", "")).strip()
                record["seller_phone"] = str(record.get("seller_phone", "")).strip()
                
                # Generate image URL using loremflickr, which is more reliable for placeholder car images
                safe_name = re.sub(r'[^A-Za-z0-9]+', '-', f"{record['company']} {record['model']}").strip('-').lower()
                record["image_url"] = f"https://loremflickr.com/640/360/{safe_name},car"
                valid_records.append(record)
            except Exception as e:
                print(f"Error processing listing {i} ({record.get('listing_id', 'unknown')}): {e}")
                continue
        print(f"Successfully loaded {len(valid_records)} valid listings out of {len(records)}")
        return valid_records
    except Exception as e:
        print(f"Critical error in get_all_listings: {e}")
        import traceback
        traceback.print_exc()
        return []


def get_current_user(token: str = Header(..., alias="Authorization")):
    if not token.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    token = token.removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token payload")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


class SignupRequest(BaseModel):
    name: str
    email: str
    phone: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class ListingRequest(BaseModel):
    company: str
    model: str
    variant: Optional[str] = ""
    year: int
    mileage: float
    fuel_type: str
    transmission: str
    engine_capacity: Optional[str] = ""
    color: Optional[str] = ""
    condition: str
    registered_city: Optional[str] = ""
    price: float
    description: Optional[str] = ""


class FraudCheckRequest(BaseModel):
    listing_id: str


class RecommendRequest(BaseModel):
    listing_id: str


class PriceSuggestRequest(BaseModel):
    listing_id: str


@app.on_event("startup")
def startup_event():
    print("Starting up backend...")
    try:
        initialize_storage()
        print("✓ Storage initialized")
    except Exception as e:
        print(f"✗ Storage initialization failed: {e}")
    
    try:
        initialize_chroma()
        print("✓ ChromaDB initialized")
    except Exception as e:
        print(f"✗ ChromaDB initialization failed: {e}")
    
    print("Backend startup complete")


@app.post("/signup")
def signup(request: SignupRequest):
    if not validate_email(request.email):
        raise HTTPException(status_code=400, detail="Invalid email format")
    if get_user_by_email(request.email):
        raise HTTPException(status_code=400, detail="Email already registered")
    if not validate_phone(request.phone):
        raise HTTPException(status_code=400, detail="Phone must be 03XXXXXXXXX")
    if not validate_password(request.password):
        raise HTTPException(status_code=400, detail="Password must be 6 characters and include letters and numbers")

    user_id = str(uuid.uuid4())
    row = {
        "user_id": user_id,
        "name": request.name.strip(),
        "email": request.email.lower().strip(),
        "phone": request.phone.strip(),
        "password_hash": hash_password(request.password),
        "created_at": datetime.datetime.utcnow().isoformat()
    }
    with lock:
        df = read_csv(USERS_CSV)
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        df.to_csv(USERS_CSV, index=False)

    token = create_access_token({"sub": user_id})
    return {"message": "Signup successful", "access_token": token, "user": {"user_id": user_id, "name": row["name"], "email": row["email"], "phone": row["phone"]}}


@app.post("/login")
def login(request: LoginRequest):
    user = get_user_by_email(request.email)
    if user is None or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": user["user_id"]})
    return {"message": "Login successful", "access_token": token, "user": {"user_id": user["user_id"], "name": user["name"], "email": user["email"], "phone": user["phone"]}}


@app.post("/add-listing")
def add_listing(request: ListingRequest, user: dict = Depends(get_current_user)):
    validate_car_fields(request.dict())
    # Note: CarQuery API validation disabled due to API unavailability
    # if not validate_car_query(request.company, request.model):
    #     raise HTTPException(status_code=400, detail="Invalid car company/model combination")

    listing_id = str(uuid.uuid4())
    row = {
        "listing_id": listing_id,
        "user_id": user["user_id"],
        "seller_name": user["name"],
        "seller_email": user["email"],
        "seller_phone": user["phone"],
        "company": request.company.strip(),
        "model": request.model.strip(),
        "variant": request.variant or "",
        "year": request.year,
        "mileage": request.mileage,
        "fuel_type": request.fuel_type,
        "transmission": request.transmission,
        "engine_capacity": request.engine_capacity or "",
        "color": request.color or "",
        "condition": request.condition,
        "registered_city": request.registered_city or "",
        "price": request.price,
        "description": request.description or "",
        "posted_at": datetime.datetime.utcnow().isoformat()
    }
    all_listings = get_all_listings()
    fraud_result = run_fraud_check(row)
    if fraud_result["fraud_score"] > 50:
        save_fraud_listing(row, fraud_result)
        return {"warning": "Listing flagged as suspicious and not posted.", "fraud_score": fraud_result["fraud_score"], "fraud_reasons": fraud_result["fraud_reasons"]}

    with lock:
        df = read_csv(LISTINGS_CSV)
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
        df.to_csv(LISTINGS_CSV, index=False)

    if chroma_collection is not None:
        document = create_listing_document(row)
        embedding = ollama_client.embed(document)
        chroma_collection.add(
            ids=[listing_id],
            metadatas=[{
                "listing_id": listing_id,
                "company": row["company"],
                "model": row["model"],
                "year": str(row["year"]),
                "price": str(row["price"]),
                "condition": row["condition"],
                "seller_name": row["seller_name"]
            }],
            documents=[document],
            embeddings=[embedding]
        )

    return {"message": "Listing posted successfully", "listing_id": listing_id}


@app.get("/listings")
def listings():
    try:
        all_listings = get_all_listings()
        return {"listings": all_listings}
    except Exception as e:
        print(f"Error in /listings endpoint: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Failed to fetch listings: {str(e)}")


@app.get("/my-listings")
def my_listings(user: dict = Depends(get_current_user)):
    all_listings = get_all_listings()
    user_listings = [listing for listing in all_listings if listing.get("user_id") == user["user_id"]]
    return {"listings": user_listings}


@app.put("/update-listing/{listing_id}")
def update_listing(listing_id: str, request: ListingRequest, user: dict = Depends(get_current_user)):
    validate_car_fields(request.dict())
    df = read_csv(LISTINGS_CSV)
    idx = df.index[df["listing_id"] == listing_id]
    if idx.empty:
        raise HTTPException(status_code=404, detail="Listing not found")
    existing = df.loc[idx[0]].to_dict()
    if existing.get("user_id") != user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only update your own listings")

    updated_row = {
        "listing_id": listing_id,
        "user_id": existing.get("user_id", user["user_id"]),
        "seller_name": existing.get("seller_name", user["name"]),
        "seller_email": existing.get("seller_email", user["email"]),
        "seller_phone": existing.get("seller_phone", user["phone"]),
        "company": request.company.strip(),
        "model": request.model.strip(),
        "variant": request.variant or "",
        "year": request.year,
        "mileage": request.mileage,
        "fuel_type": request.fuel_type,
        "transmission": request.transmission,
        "engine_capacity": request.engine_capacity or "",
        "color": request.color or "",
        "condition": request.condition,
        "registered_city": request.registered_city or "",
        "price": request.price,
        "description": request.description or "",
        "posted_at": existing.get("posted_at", datetime.datetime.utcnow().isoformat())
    }

    with lock:
        for key, value in updated_row.items():
            df.at[idx[0], key] = value
        df.to_csv(LISTINGS_CSV, index=False)

    update_listing_in_chroma(updated_row)
    return {"message": "Listing updated successfully", "listing_id": listing_id}


@app.delete("/delete-listing/{listing_id}")
def delete_listing(listing_id: str, user: dict = Depends(get_current_user)):
    df = read_csv(LISTINGS_CSV)
    idx = df.index[df["listing_id"] == listing_id]
    if idx.empty:
        raise HTTPException(status_code=404, detail="Listing not found")
    existing = df.loc[idx[0]].to_dict()
    if existing.get("user_id") != user["user_id"]:
        raise HTTPException(status_code=403, detail="You can only delete your own listings")

    with lock:
        df = df.drop(idx)
        df.to_csv(LISTINGS_CSV, index=False)

    remove_listing_from_chroma(listing_id)
    return {"message": "Listing deleted successfully", "listing_id": listing_id}


@app.post("/fraud-check")
def fraud_check(request: FraudCheckRequest):
    listings = get_all_listings()
    target = next((item for item in listings if item["listing_id"] == request.listing_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Listing not found")
    result = run_fraud_check(target)
    return {"listing_id": request.listing_id, "fraud_score": result["fraud_score"], "fraud_reasons": result["fraud_reasons"]}


@app.post("/recommend")
def recommend(request: RecommendRequest):
    listings = get_all_listings()
    target = next((item for item in listings if item["listing_id"] == request.listing_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Listing not found")
    similar = recommendation_agent.find_similar(target, top_n=5)
    return {"listing_id": request.listing_id, "recommendations": similar}


@app.post("/price-suggest")
def price_suggest(request: PriceSuggestRequest):
    listings = get_all_listings()
    target = next((item for item in listings if item["listing_id"] == request.listing_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="Listing not found")
    similar = recommendation_agent.find_similar(target, top_n=10)
    price_data = price_agent.suggest_price(target, similar)
    return {"listing_id": request.listing_id, **price_data}


@app.get("/car-makes")
def car_makes():
    try:
        response = requests.get(car_query_api, params={"cmd": "getMakes", "sold_in_us": "1"}, timeout=10, verify=False)
        response.raise_for_status()
        data = response.json()
        makes = [item.get("make_display", item.get("make_name", "")) for item in data.get("Makes", [])]
        makes = sorted({make for make in makes if make})
        return {"makes": makes}
    except Exception:
        raise HTTPException(status_code=503, detail="Unable to fetch car makes")


@app.get("/car-models")
def car_models(make: str):
    try:
        response = requests.get(car_query_api, params={"cmd": "getModels", "make": make}, timeout=10, verify=False)
        response.raise_for_status()
        data = response.json()
        models = sorted({item.get("model_name", "") for item in data.get("Models", []) if item.get("model_name")})
        return {"models": models}
    except Exception:
        raise HTTPException(status_code=503, detail="Unable to fetch car models")
