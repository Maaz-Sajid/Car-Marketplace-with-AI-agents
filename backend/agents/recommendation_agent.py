from typing import List, Dict

from .ollama_client import OllamaClient


class RecommendationAgent:
    def __init__(self, chroma_collection, ollama_client: OllamaClient):
        self.collection = chroma_collection
        self.ollama_client = ollama_client

    def _flatten_listing(self, listing: Dict) -> str:
        parts = [
            listing.get("company", ""),
            listing.get("model", ""),
            listing.get("variant", ""),
            str(listing.get("year", "")),
            listing.get("condition", ""),
            str(listing.get("price", "")),
            listing.get("description", ""),
        ]
        return " | ".join([part for part in parts if part])

    def find_similar(self, listing: Dict, top_n: int = 5) -> List[Dict]:
        if self.collection is None:
            return self._fallback_similar(listing, top_n)

        query_text = self._flatten_listing(listing)
        query_embedding = self.ollama_client.embed(query_text)
        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=top_n,
                include=["metadatas", "distances"],
            )
            hits = []
            for metadata, distance in zip(results.get("metadatas", [[]])[0], results.get("distances", [[]])[0]):
                if metadata.get("listing_id") == listing.get("listing_id"):
                    continue
                hits.append({
                    "listing_id": metadata.get("listing_id"),
                    "company": metadata.get("company"),
                    "model": metadata.get("model"),
                    "year": metadata.get("year"),
                    "price": float(metadata.get("price", 0)),
                    "condition": metadata.get("condition"),
                    "score": float(distance)
                })
            return hits[:top_n]
        except Exception:
            return self._fallback_similar(listing, top_n)

    def _fallback_similar(self, listing: Dict, top_n: int = 5) -> List[Dict]:
        return [{
            "listing_id": "fallback-1",
            "company": listing.get("company"),
            "model": listing.get("model"),
            "year": listing.get("year"),
            "price": listing.get("price", 0),
            "condition": listing.get("condition"),
            "score": 0.0,
        }]
