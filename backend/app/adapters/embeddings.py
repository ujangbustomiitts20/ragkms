"""Embedding Provider Adapters: Ollama, Sentence Transformers, HuggingFace Local, OpenAI-Compatible, Local Hash."""

import hashlib
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx
import numpy as np

from app.core.config import get_settings
from app.core.security import decrypt_secret, validate_endpoint_url


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    dimension: int
    latency_ms: int
    provider: str
    model_identifier: str


def _l2_normalize(vec: list[float]) -> list[float]:
    arr = np.array(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 0:
        arr = arr / norm
    return arr.tolist()


class EmbeddingAdapter(ABC):
    provider_name: str = "base"

    @abstractmethod
    def test_connection(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> EmbeddingResult:
        raise NotImplementedError


class OllamaEmbeddingAdapter(EmbeddingAdapter):
    provider_name = "ollama"

    def __init__(
        self,
        model_identifier: str,
        endpoint: str | None = None,
        batch_size: int = 16,
        normalize: bool = True,
        query_instruction: str | None = None,
        document_instruction: str | None = None,
    ) -> None:
        settings = get_settings()
        self.model_identifier = model_identifier
        self.endpoint = validate_endpoint_url(endpoint or settings.OLLAMA_BASE_URL, allow_private=True).rstrip("/")
        self.batch_size = max(1, batch_size)
        self.normalize = normalize
        self.query_instruction = query_instruction or ""
        self.document_instruction = document_instruction or ""

    def test_connection(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.get(f"{self.endpoint}/api/tags")
                r.raise_for_status()
                models = [m.get("name") for m in r.json().get("models", [])]
            return {
                "ok": True,
                "provider": self.provider_name,
                "endpoint": self.endpoint,
                "available_models": models,
                "target_model_installed": any(
                    m == self.model_identifier or (m and m.startswith(f"{self.model_identifier}:"))
                    for m in models
                ),
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }
        except Exception as exc:
            return {
                "ok": False,
                "provider": self.provider_name,
                "endpoint": self.endpoint,
                "error": str(exc),
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult([], 0, 0, self.provider_name, self.model_identifier)
        prefix = self.query_instruction if is_query else self.document_instruction
        prepared = [f"{prefix}{t}" if prefix else t for t in texts]
        t0 = time.perf_counter()
        all_vectors: list[list[float]] = []
        with httpx.Client(timeout=120.0) as client:
            for start in range(0, len(prepared), self.batch_size):
                batch = prepared[start : start + self.batch_size]
                resp = client.post(
                    f"{self.endpoint}/api/embed",
                    json={"model": self.model_identifier, "input": batch},
                )
                if resp.status_code == 501:
                    raise RuntimeError(
                        f"Model Ollama '{self.model_identifier}' tidak mendukung endpoint /api/embed (HTTP 501). "
                        "Gunakan model embedding khusus seperti 'nomic-embed-text' atau 'bge-m3'."
                    )
                resp.raise_for_status()
                data = resp.json()
                embs = data.get("embeddings") or []
                for vec in embs:
                    all_vectors.append(_l2_normalize(vec) if self.normalize else [float(x) for x in vec])
        dim = len(all_vectors[0]) if all_vectors else 0
        return EmbeddingResult(
            vectors=all_vectors,
            dimension=dim,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            provider=self.provider_name,
            model_identifier=self.model_identifier,
        )


class SentenceTransformersAdapter(EmbeddingAdapter):
    provider_name = "sentence_transformers"
    _model_cache: dict[str, Any] = {}

    def __init__(
        self,
        model_identifier: str,
        device: str = "auto",
        batch_size: int = 16,
        normalize: bool = True,
        query_instruction: str | None = None,
        document_instruction: str | None = None,
    ) -> None:
        self.model_identifier = model_identifier
        self.device = device
        self.batch_size = max(1, batch_size)
        self.normalize = normalize
        self.query_instruction = query_instruction or ""
        self.document_instruction = document_instruction or ""

    def _is_installed(self) -> bool:
        try:
            import sentence_transformers  # noqa: F401

            return True
        except ImportError:
            return False

    def test_connection(self) -> dict[str, Any]:
        if not self._is_installed():
            return {
                "ok": False,
                "provider": self.provider_name,
                "error": "Package 'sentence-transformers' belum terpasang. Install optional extra '.[ml-local]' atau gunakan Ollama.",
            }
        return {"ok": True, "provider": self.provider_name, "model_identifier": self.model_identifier, "device": self.device}

    def _load(self) -> Any:
        if not self._is_installed():
            raise RuntimeError("Package 'sentence-transformers' is not installed on this host")
        if self.model_identifier not in self._model_cache:
            from sentence_transformers import SentenceTransformer

            settings = get_settings()
            dev = None if self.device == "auto" else self.device
            self._model_cache[self.model_identifier] = SentenceTransformer(
                self.model_identifier,
                device=dev,
                cache_folder=settings.LOCAL_MODELS_DIR,
            )
        return self._model_cache[self.model_identifier]

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult([], 0, 0, self.provider_name, self.model_identifier)
        t0 = time.perf_counter()
        model = self._load()
        prefix = self.query_instruction if is_query else self.document_instruction
        prepared = [f"{prefix}{t}" if prefix else t for t in texts]
        arr = model.encode(
            prepared,
            batch_size=self.batch_size,
            normalize_embeddings=self.normalize,
            show_progress_bar=False,
        )
        vecs = [row.tolist() for row in arr]
        return EmbeddingResult(
            vectors=vecs,
            dimension=len(vecs[0]) if vecs else 0,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            provider=self.provider_name,
            model_identifier=self.model_identifier,
        )


class OpenAICompatibleEmbeddingAdapter(EmbeddingAdapter):
    provider_name = "openai_compatible"

    def __init__(
        self,
        model_identifier: str,
        endpoint: str,
        api_key: str | None = None,
        batch_size: int = 32,
        normalize: bool = True,
    ) -> None:
        self.model_identifier = model_identifier
        self.endpoint = validate_endpoint_url(endpoint, allow_private=True).rstrip("/")
        self.api_key = api_key
        self.batch_size = max(1, batch_size)
        self.normalize = normalize

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        return h

    def test_connection(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=15.0) as client:
                r = client.get(f"{self.endpoint}/models", headers=self._headers())
                return {
                    "ok": r.status_code < 400,
                    "provider": self.provider_name,
                    "endpoint": self.endpoint,
                    "status_code": r.status_code,
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                }
        except Exception as exc:
            return {
                "ok": False,
                "provider": self.provider_name,
                "endpoint": self.endpoint,
                "error": str(exc),
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult([], 0, 0, self.provider_name, self.model_identifier)
        t0 = time.perf_counter()
        all_vectors: list[list[float]] = []
        with httpx.Client(timeout=120.0) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                resp = client.post(
                    f"{self.endpoint}/embeddings",
                    headers=self._headers(),
                    json={"model": self.model_identifier, "input": batch},
                )
                resp.raise_for_status()
                items = sorted(resp.json().get("data", []), key=lambda x: x.get("index", 0))
                for item in items:
                    vec = item["embedding"]
                    all_vectors.append(_l2_normalize(vec) if self.normalize else [float(x) for x in vec])
        return EmbeddingResult(
            vectors=all_vectors,
            dimension=len(all_vectors[0]) if all_vectors else 0,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            provider=self.provider_name,
            model_identifier=self.model_identifier,
        )


class LocalHashProjectionEmbeddingAdapter(EmbeddingAdapter):
    """
    Deterministic zero-dependency local feature-hashing + n-gram semantic-bag embedding adapter.
    Clearly labeled as `local_hash` for offline CPU fallback / fast deterministic testing when
    neural embedding models are unavailable.
    """

    provider_name = "local_hash"

    def __init__(self, model_identifier: str = "ragkms-hash-v1", dimension: int = 384, normalize: bool = True) -> None:
        self.model_identifier = model_identifier
        self.dimension = max(64, dimension)
        self.normalize = normalize

    def test_connection(self) -> dict[str, Any]:
        return {
            "ok": True,
            "provider": self.provider_name,
            "model_identifier": self.model_identifier,
            "dimension": self.dimension,
            "note": "Offline deterministic hash-projection adapter (CPU zero-dependency).",
        }

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dimension, dtype=np.float32)
        tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
        features = list(tokens)
        # Add word bigrams + character trigrams for robust Indonesian/English morphological matching
        for i in range(len(tokens) - 1):
            features.append(f"{tokens[i]}_{tokens[i + 1]}")
        for tok in tokens:
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append(f"c:{tok[i : i + 3]}")
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.5 if not feat.startswith("c:") else 0.5
            vec[idx] += sign * weight
        norm = float(np.linalg.norm(vec))
        if self.normalize and norm > 0:
            vec = vec / norm
        elif norm == 0:
            vec[0] = 1.0
        return vec.tolist()

    def embed_texts(self, texts: list[str], *, is_query: bool = False) -> EmbeddingResult:
        t0 = time.perf_counter()
        vecs = [self._embed_one(t) for t in texts]
        return EmbeddingResult(
            vectors=vecs,
            dimension=self.dimension,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            provider=self.provider_name,
            model_identifier=self.model_identifier,
        )


def build_embedding_adapter(model_row: Any, *, allow_cloud: bool = False) -> EmbeddingAdapter:
    """Instantiate the configured embedding adapter while enforcing cloud egress privacy policy."""
    settings = get_settings()
    if getattr(model_row, "is_cloud", False):
        if not settings.CLOUD_AI_ENABLED or not allow_cloud:
            raise PermissionError(
                "Pengiriman dokumen ke provider embedding cloud dinonaktifkan oleh kebijakan privasi sistem/Knowledge Base."
            )

    provider = str(model_row.provider).lower()
    if provider == "ollama":
        return OllamaEmbeddingAdapter(
            model_identifier=model_row.model_identifier,
            endpoint=model_row.endpoint,
            batch_size=model_row.batch_size,
            normalize=model_row.normalize_embeddings,
            query_instruction=model_row.query_instruction,
            document_instruction=model_row.document_instruction,
        )
    if provider in {"sentence_transformers", "huggingface_local"}:
        return SentenceTransformersAdapter(
            model_identifier=model_row.model_identifier,
            device=model_row.device,
            batch_size=model_row.batch_size,
            normalize=model_row.normalize_embeddings,
            query_instruction=model_row.query_instruction,
            document_instruction=model_row.document_instruction,
        )
    if provider == "openai_compatible":
        api_key = decrypt_secret(model_row.encrypted_api_key)
        return OpenAICompatibleEmbeddingAdapter(
            model_identifier=model_row.model_identifier,
            endpoint=model_row.endpoint or "",
            api_key=api_key,
            batch_size=model_row.batch_size,
            normalize=model_row.normalize_embeddings,
        )
    if provider == "local_hash":
        return LocalHashProjectionEmbeddingAdapter(
            model_identifier=model_row.model_identifier,
            dimension=model_row.dimension,
            normalize=model_row.normalize_embeddings,
        )
    raise ValueError(f"Unsupported embedding provider: {provider}")


def summarize_embedding_preview(vectors: list[list[float]], latency_ms: int) -> dict[str, Any]:
    if not vectors:
        return {"count": 0, "dimension": 0, "latency_ms": latency_ms}
    arr = np.array(vectors[0], dtype=np.float32)
    return {
        "count": len(vectors),
        "dimension": int(arr.shape[0]),
        "l2_norm": round(float(np.linalg.norm(arr)), 6),
        "min_value": round(float(np.min(arr)), 6),
        "max_value": round(float(np.max(arr)), 6),
        "mean_value": round(float(np.mean(arr)), 6),
        "sample_head_8": [round(float(x), 5) for x in arr[:8]],
        "latency_ms": latency_ms,
    }
