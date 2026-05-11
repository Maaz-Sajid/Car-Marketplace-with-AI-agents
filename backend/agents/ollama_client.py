import os
import hashlib
import json
import random
import subprocess
from typing import List

import requests


class OllamaClient:
    def __init__(self):
        self.model = os.getenv("OLLAMA_MODEL", "llama2")
        self.server_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
        self.use_http = os.getenv("OLLAMA_HTTP", "0") == "1"
        self.available_http = self.check_http()
        self.available_cli = self.check_cli()

    def check_http(self) -> bool:
        if not self.use_http:
            return False
        try:
            response = requests.get(f"{self.server_url}/models", timeout=5)
            return response.status_code == 200
        except Exception:
            return False

    def check_cli(self) -> bool:
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=5)
            return result.returncode == 0
        except Exception:
            return False

    def embed(self, text: str, dimensions: int = 128) -> List[float]:
        if self.available_http:
            return self._embed_http(text)
        if self.available_cli:
            embedded = self._embed_cli(text)
            if embedded:
                return embedded
        return self._fallback_embedding(text, dimensions)

    def _embed_http(self, text: str) -> List[float]:
        try:
            payload = {"model": self.model, "text": text}
            response = requests.post(f"{self.server_url}/embed", json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()
            return data.get("embedding") or self._fallback_embedding(text)
        except Exception:
            return self._fallback_embedding(text)

    def _embed_cli(self, text: str) -> List[float]:
        try:
            proc = subprocess.run(["ollama", "embed", self.model, text], capture_output=True, text=True, timeout=15)
            if proc.returncode != 0:
                return []
            return json.loads(proc.stdout).get("embedding", [])
        except Exception:
            return []

    def explain(self, prompt: str) -> str:
        if self.available_http:
            return self._explain_http(prompt)
        if self.available_cli:
            return self._explain_cli(prompt)
        return self._fallback_explanation(prompt)

    def _explain_http(self, prompt: str) -> str:
        try:
            payload = {"model": self.model, "prompt": prompt, "max_tokens": 200}
            response = requests.post(f"{self.server_url}/predict", json=payload, timeout=20)
            response.raise_for_status()
            data = response.json()
            return data.get("text", "")
        except Exception:
            return self._fallback_explanation(prompt)

    def _explain_cli(self, prompt: str) -> str:
        try:
            proc = subprocess.run(["ollama", "run", self.model, prompt], capture_output=True, text=True, timeout=20)
            if proc.returncode != 0:
                return self._fallback_explanation(prompt)
            return proc.stdout.strip()
        except Exception:
            return self._fallback_explanation(prompt)

    def _fallback_embedding(self, text: str, dimensions: int = 128) -> List[float]:
        seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], 16)
        rng = random.Random(seed)
        return [rng.random() for _ in range(dimensions)]

    def _fallback_explanation(self, prompt: str) -> str:
        return "Ollama not available locally; using fallback logic. " + prompt[:200]
