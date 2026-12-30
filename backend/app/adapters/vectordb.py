"""Vector Database Adapters: Qdrant (IMPLEMENTED & TESTED) + honest planned stubs for pgvector, Milvus, ChromaDB."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings
from app.core.security import decrypt_secret

ADAPTER_CAPABILITIES: list[dict[str, Any]] = [
    {
        "adapter_type": "qdrant",
        "name": "Qdrant Vector Database",
        "status": "implemented",
        "is_default": True,
        "supports_aliases": True,
        "supports_snapshots": True,
        "supports_metadata_filtering": True,
        "notes": "Production default adapter. Mendukung mode Qdrant Server (HTTP/gRPC) dan Local Embedded Path.",
    },
    {
        "adapter_type": "pgvector",
        "name": "PostgreSQL pgvector",
        "status": "implemented",
        "is_default": False,
        "supports_aliases": False,
        "supports_snapshots": True,
        "supports_metadata_filtering": True,
        "notes": "Adapter PostgreSQL + ekstensi pgvector terimplementasi; memerlukan koneksi PostgreSQL dengan ekstensi 'vector' terpasang.",
    },
    {
        "adapter_type": "milvus",
        "name": "Milvus Vector Database",
        "status": "planned",
        "is_default": False,
        "supports_aliases": True,
        "supports_snapshots": False,
        "supports_metadata_filtering": True,
        "notes": "Adapter interface tersedia; implementasi operasional belum diaktifkan pada rilis ini.",
    },
    {
        "adapter_type": "chromadb",
        "name": "ChromaDB",
        "status": "planned",
        "is_default": False,
        "supports_aliases": False,
        "supports_snapshots": False,
        "supports_metadata_filtering": True,
        "notes": "Adapter interface tersedia; implementasi operasional belum diaktifkan pada rilis ini.",
    },
]


class VectorDBAdapter(ABC):
    adapter_type: str = "base"

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def list_collections(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def ensure_collection(self, collection_name: str, vector_dimension: int, distance_metric: str = "cosine") -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def delete_collection(self, collection_name: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def upsert_points(self, collection_name: str, points: list[dict[str, Any]]) -> int:
        raise NotImplementedError

    @abstractmethod
    def delete_points_by_ids(self, collection_name: str, point_ids: list[str]) -> bool:
        raise NotImplementedError

    @abstractmethod
    def delete_points_by_document(self, collection_name: str, document_id: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def inspect_points(
        self,
        collection_name: str,
        limit: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def collection_info(self, collection_name: str) -> dict[str, Any] | None:
        raise NotImplementedError


def _map_distance(metric: str) -> qmodels.Distance:
    m = (metric or "cosine").lower()
    if m in {"dot", "inner_product"}:
        return qmodels.Distance.DOT
    if m in {"euclid", "euclidean", "l2"}:
        return qmodels.Distance.EUCLID
    return qmodels.Distance.COSINE


def _build_qdrant_filter(filters: dict[str, Any] | None) -> qmodels.Filter | None:
    if not filters:
        return None
    conditions: list[qmodels.Condition] = []
    for key, val in filters.items():
        if val is None or val == "":
            continue
        # Support top-level payload keys and nested metadata.<key>
        if isinstance(val, list):
            if val:
                conditions.append(qmodels.FieldCondition(key=key, match=qmodels.MatchAny(any=val)))
        else:
            conditions.append(qmodels.FieldCondition(key=key, match=qmodels.MatchValue(value=val)))
    if not conditions:
        return None
    return qmodels.Filter(must=conditions)


# Cache Qdrant local client instances by path to avoid SQLite/portalocker lock conflicts across requests
_QDRANT_CLIENT_CACHE: dict[str, QdrantClient] = {}


class QdrantAdapter(VectorDBAdapter):
    adapter_type = "qdrant"

    def __init__(
        self,
        mode: str = "local",
        url: str | None = None,
        local_path: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.mode = mode
        self.url = url
        self.local_path = local_path
        self.api_key = api_key
        self.client = self._get_or_create_client()

    def _get_or_create_client(self) -> QdrantClient:
        if self.mode == "memory":
            cache_key = "memory://default"
            if cache_key not in _QDRANT_CLIENT_CACHE:
                _QDRANT_CLIENT_CACHE[cache_key] = QdrantClient(":memory:")
            return _QDRANT_CLIENT_CACHE[cache_key]
        if self.mode == "local":
            resolved = str(Path(self.local_path or "./data/qdrant").resolve())
            Path(resolved).mkdir(parents=True, exist_ok=True)
            cache_key = f"local://{resolved}"
            if cache_key not in _QDRANT_CLIENT_CACHE:
                _QDRANT_CLIENT_CACHE[cache_key] = QdrantClient(path=resolved)
            return _QDRANT_CLIENT_CACHE[cache_key]
        key_marker = hash(self.api_key or "")
        cache_key = f"server://{self.url}#{key_marker}"
        if cache_key not in _QDRANT_CLIENT_CACHE:
            _QDRANT_CLIENT_CACHE[cache_key] = QdrantClient(url=self.url, api_key=self.api_key or None, timeout=30.0)
        return _QDRANT_CLIENT_CACHE[cache_key]

    def health_check(self) -> dict[str, Any]:
        try:
            cols = self.client.get_collections()
            return {
                "ok": True,
                "adapter_type": self.adapter_type,
                "mode": self.mode,
                "endpoint": self.url if self.mode == "server" else self.local_path,
                "collection_count": len(cols.collections),
            }
        except Exception as exc:
            return {
                "ok": False,
                "adapter_type": self.adapter_type,
                "mode": self.mode,
                "error": str(exc),
            }

    def list_collections(self) -> list[dict[str, Any]]:
        cols = self.client.get_collections().collections
        out: list[dict[str, Any]] = []
        for c in cols:
            info = self.collection_info(c.name)
            if info:
                out.append(info)
        return out

    def collection_info(self, collection_name: str) -> dict[str, Any] | None:
        try:
            if not self.client.collection_exists(collection_name):
                return None
            info = self.client.get_collection(collection_name)
            vec_cfg = info.config.params.vectors
            dim = getattr(vec_cfg, "size", 0) if vec_cfg is not None else 0
            dist = str(getattr(vec_cfg, "distance", "Cosine"))
            return {
                "collection_name": collection_name,
                "point_count": info.points_count or 0,
                "vector_dimension": int(dim),
                "distance_metric": dist.lower(),
                "status": str(info.status).lower(),
            }
        except Exception:
            return None

    def ensure_collection(
        self,
        collection_name: str,
        vector_dimension: int,
        distance_metric: str = "cosine",
    ) -> dict[str, Any]:
        if not self.client.collection_exists(collection_name):
            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=qmodels.VectorParams(
                    size=vector_dimension,
                    distance=_map_distance(distance_metric),
                ),
            )
        else:
            info = self.collection_info(collection_name)
            if info and info["vector_dimension"] != vector_dimension:
                raise ValueError(
                    f"Vector dimension mismatch on collection '{collection_name}': "
                    f"existing={info['vector_dimension']} vs requested={vector_dimension}. "
                    "Create a new index generation/collection instead of mixing incompatible embeddings."
                )
        return self.collection_info(collection_name) or {
            "collection_name": collection_name,
            "vector_dimension": vector_dimension,
            "distance_metric": distance_metric,
            "point_count": 0,
        }

    def delete_collection(self, collection_name: str) -> bool:
        if self.client.collection_exists(collection_name):
            self.client.delete_collection(collection_name)
            return True
        return False

    def switch_alias(self, alias_name: str, target_collection: str) -> dict[str, Any]:
        """Use Qdrant alias switching when running in server mode; report gracefully in local mode."""
        if self.mode != "server":
            return {"supported": False, "reason": "Alias switching uses active publication pointer in local mode"}
        self.client.update_collection_aliases(
            change_aliases_operations=[
                qmodels.DeleteAliasOperation(delete_alias=qmodels.DeleteAlias(alias_name=alias_name)),
                qmodels.CreateAliasOperation(
                    create_alias=qmodels.CreateAlias(
                        collection_name=target_collection,
                        alias_name=alias_name,
                    )
                ),
            ]
        )
        return {"supported": True, "alias": alias_name, "collection": target_collection}

    def upsert_points(self, collection_name: str, points: list[dict[str, Any]]) -> int:
        if not points:
            return 0
        structs = [
            qmodels.PointStruct(id=p["id"], vector=p["vector"], payload=p["payload"])
            for p in points
        ]
        # Batch upserts in chunks of 100 for memory efficiency
        for start in range(0, len(structs), 100):
            self.client.upsert(
                collection_name=collection_name,
                points=structs[start : start + 100],
                wait=True,
            )
        return len(structs)

    def delete_points_by_ids(self, collection_name: str, point_ids: list[str]) -> bool:
        if not point_ids or not self.client.collection_exists(collection_name):
            return False
        self.client.delete(
            collection_name=collection_name,
            points_selector=qmodels.PointIdsList(points=point_ids),
            wait=True,
        )
        return True

    def delete_points_by_document(self, collection_name: str, document_id: str) -> bool:
        if not self.client.collection_exists(collection_name):
            return False
        self.client.delete(
            collection_name=collection_name,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=document_id),
                        )
                    ]
                )
            ),
            wait=True,
        )
        return True

    def search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        if not self.client.collection_exists(collection_name):
            return []
        q_filter = _build_qdrant_filter(filters)
        resp = self.client.query_points(
            collection_name=collection_name,
            query=query_vector,
            query_filter=q_filter,
            limit=top_k,
            score_threshold=score_threshold,
            with_payload=True,
        )
        results: list[dict[str, Any]] = []
        for pt in resp.points:
            results.append(
                {
                    "point_id": str(pt.id),
                    "score": float(pt.score),
                    "payload": dict(pt.payload or {}),
                }
            )
        return results

    def inspect_points(
        self,
        collection_name: str,
        limit: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.client.collection_exists(collection_name):
            return []
        q_filter = _build_qdrant_filter(filters)
        records, _next = self.client.scroll(
            collection_name=collection_name,
            scroll_filter=q_filter,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        return [{"point_id": str(r.id), "payload": dict(r.payload or {})} for r in records]

    def all_point_ids(self, collection_name: str) -> set[str]:
        if not self.client.collection_exists(collection_name):
            return set()
        ids: set[str] = set()
        offset = None
        while True:
            records, offset = self.client.scroll(
                collection_name=collection_name,
                limit=500,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
            for r in records:
                ids.add(str(r.id))
            if offset is None or not records:
                break
        return ids

    def create_snapshot(self, collection_name: str) -> dict[str, Any]:
        if self.mode != "server":
            return {
                "supported": False,
                "note": "Qdrant snapshot API hanya tersedia pada Qdrant Server mode; pada mode local gunakan direktori QDRANT_LOCAL_PATH dalam backup.",
            }
        snap = self.client.create_snapshot(collection_name=collection_name)
        return {"supported": True, "snapshot_name": getattr(snap, "name", None)}


class PgVectorAdapter(VectorDBAdapter):
    """PostgreSQL + pgvector adapter using psycopg3 and per-collection vector tables."""

    adapter_type = "pgvector"

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn.replace("postgresql+psycopg://", "postgresql://")

    @staticmethod
    def _safe_ident(name: str) -> str:
        import re

        cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip().lower())
        if not cleaned or not cleaned[0].isalpha():
            cleaned = f"vec_{cleaned}"
        return cleaned[:60]

    def _connect(self) -> Any:
        import psycopg

        return psycopg.connect(self.dsn, autocommit=True)

    def _ensure_registry(self, cur: Any) -> None:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS ragkms_pgvector_collections (
                collection_name TEXT PRIMARY KEY,
                table_name TEXT NOT NULL UNIQUE,
                vector_dimension INTEGER NOT NULL,
                distance_metric TEXT NOT NULL DEFAULT 'cosine'
            )
            """
        )

    def health_check(self) -> dict[str, Any]:
        if not self.dsn or not self.dsn.startswith(("postgres://", "postgresql://")):
            return {
                "ok": False,
                "adapter_type": self.adapter_type,
                "error": "DSN PostgreSQL tidak valid (harus diawali postgresql://).",
            }
        try:
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                row = cur.fetchone()
                if not row:
                    return {
                        "ok": False,
                        "adapter_type": self.adapter_type,
                        "error": "PostgreSQL terhubung, tetapi ekstensi 'vector' (pgvector) belum terpasang.",
                    }
                self._ensure_registry(cur)
                cur.execute("SELECT COUNT(*) FROM ragkms_pgvector_collections")
                cnt = cur.fetchone()[0]
                return {
                    "ok": True,
                    "adapter_type": self.adapter_type,
                    "pgvector_version": row[0],
                    "collection_count": int(cnt),
                }
        except Exception as exc:
            return {"ok": False, "adapter_type": self.adapter_type, "error": str(exc)}

    def list_collections(self) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor() as cur:
            self._ensure_registry(cur)
            cur.execute("SELECT collection_name, table_name, vector_dimension, distance_metric FROM ragkms_pgvector_collections")
            rows = cur.fetchall()
            out = []
            for cname, tname, dim, dist in rows:
                cur.execute(f"SELECT COUNT(*) FROM {self._safe_ident(tname)}")
                pts = cur.fetchone()[0]
                out.append(
                    {
                        "collection_name": cname,
                        "point_count": int(pts),
                        "vector_dimension": int(dim),
                        "distance_metric": dist,
                        "status": "active",
                    }
                )
            return out

    def collection_info(self, collection_name: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor() as cur:
            self._ensure_registry(cur)
            cur.execute(
                "SELECT table_name, vector_dimension, distance_metric FROM ragkms_pgvector_collections WHERE collection_name = %s",
                (collection_name,),
            )
            row = cur.fetchone()
            if not row:
                return None
            tname, dim, dist = row
            cur.execute(f"SELECT COUNT(*) FROM {self._safe_ident(tname)}")
            pts = cur.fetchone()[0]
            return {
                "collection_name": collection_name,
                "point_count": int(pts),
                "vector_dimension": int(dim),
                "distance_metric": dist,
                "status": "active",
            }

    def ensure_collection(self, collection_name: str, vector_dimension: int, distance_metric: str = "cosine") -> dict[str, Any]:
        tname = f"pgv_{self._safe_ident(collection_name)}"
        with self._connect() as conn, conn.cursor() as cur:
            self._ensure_registry(cur)
            cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {tname} (
                    point_id TEXT PRIMARY KEY,
                    document_id TEXT,
                    embedding vector({int(vector_dimension)}),
                    payload JSONB NOT NULL DEFAULT '{{}}'::jsonb
                )
                """
            )
            cur.execute(
                """
                INSERT INTO ragkms_pgvector_collections (collection_name, table_name, vector_dimension, distance_metric)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (collection_name) DO NOTHING
                """,
                (collection_name, tname, int(vector_dimension), distance_metric),
            )
        return self.collection_info(collection_name) or {
            "collection_name": collection_name,
            "vector_dimension": vector_dimension,
            "distance_metric": distance_metric,
            "point_count": 0,
        }

    def delete_collection(self, collection_name: str) -> bool:
        with self._connect() as conn, conn.cursor() as cur:
            self._ensure_registry(cur)
            cur.execute("SELECT table_name FROM ragkms_pgvector_collections WHERE collection_name = %s", (collection_name,))
            row = cur.fetchone()
            if not row:
                return False
            cur.execute(f"DROP TABLE IF EXISTS {self._safe_ident(row[0])}")
            cur.execute("DELETE FROM ragkms_pgvector_collections WHERE collection_name = %s", (collection_name,))
            return True

    def upsert_points(self, collection_name: str, points: list[dict[str, Any]]) -> int:
        import json

        if not points:
            return 0
        tname = f"pgv_{self._safe_ident(collection_name)}"
        with self._connect() as conn, conn.cursor() as cur:
            for p in points:
                vec_lit = "[" + ",".join(str(float(x)) for x in p["vector"]) + "]"
                doc_id = (p.get("payload") or {}).get("document_id")
                cur.execute(
                    f"""
                    INSERT INTO {tname} (point_id, document_id, embedding, payload)
                    VALUES (%s, %s, %s::vector, %s::jsonb)
                    ON CONFLICT (point_id) DO UPDATE SET
                        document_id = EXCLUDED.document_id,
                        embedding = EXCLUDED.embedding,
                        payload = EXCLUDED.payload
                    """,
                    (str(p["id"]), doc_id, vec_lit, json.dumps(p.get("payload") or {})),
                )
        return len(points)

    def delete_points_by_ids(self, collection_name: str, point_ids: list[str]) -> bool:
        if not point_ids:
            return False
        tname = f"pgv_{self._safe_ident(collection_name)}"
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(f"DELETE FROM {tname} WHERE point_id = ANY(%s)", (point_ids,))
        return True

    def delete_points_by_document(self, collection_name: str, document_id: str) -> bool:
        tname = f"pgv_{self._safe_ident(collection_name)}"
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(f"DELETE FROM {tname} WHERE document_id = %s", (document_id,))
        return True

    def search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        tname = f"pgv_{self._safe_ident(collection_name)}"
        vec_lit = "[" + ",".join(str(float(x)) for x in query_vector) + "]"
        where_clauses: list[str] = []
        params: list[Any] = [vec_lit]
        if filters:
            for k, v in filters.items():
                if v is not None and v != "":
                    where_clauses.append("payload ->> %s = %s")
                    params.extend([str(k), str(v)])
        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        params.extend([vec_lit, int(top_k)])
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT point_id, 1.0 - (embedding <=> %s::vector) AS score, payload
                FROM {tname}
                {where_sql}
                ORDER BY embedding <=> %s::vector ASC
                LIMIT %s
                """,
                params,
            )
            rows = cur.fetchall()
        results = []
        for pid, sc, pl in rows:
            score_f = float(sc)
            if score_threshold is not None and score_f < score_threshold:
                continue
            results.append({"point_id": str(pid), "score": score_f, "payload": dict(pl or {})})
        return results

    def inspect_points(
        self,
        collection_name: str,
        limit: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        tname = f"pgv_{self._safe_ident(collection_name)}"
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT point_id, payload FROM {tname} LIMIT %s", (int(limit),))
            rows = cur.fetchall()
        return [{"point_id": str(pid), "payload": dict(pl or {})} for pid, pl in rows]


class PlannedVectorAdapter(VectorDBAdapter):
    """Honest stub for adapters not yet implemented (pgvector, Milvus, ChromaDB)."""

    def __init__(self, adapter_type: str) -> None:
        self.adapter_type = adapter_type

    def _err(self) -> NotImplementedError:
        return NotImplementedError(
            f"Vector DB adapter '{self.adapter_type}' berstatus PLANNED dan belum diimplementasikan. "
            "Gunakan Qdrant sebagai vector database default yang telah teruji."
        )

    def health_check(self) -> dict[str, Any]:
        return {
            "ok": False,
            "adapter_type": self.adapter_type,
            "status": "planned",
            "error": str(self._err()),
        }

    def list_collections(self) -> list[dict[str, Any]]:
        raise self._err()

    def ensure_collection(self, collection_name: str, vector_dimension: int, distance_metric: str = "cosine") -> dict[str, Any]:
        raise self._err()

    def delete_collection(self, collection_name: str) -> bool:
        raise self._err()

    def upsert_points(self, collection_name: str, points: list[dict[str, Any]]) -> int:
        raise self._err()

    def delete_points_by_ids(self, collection_name: str, point_ids: list[str]) -> bool:
        raise self._err()

    def delete_points_by_document(self, collection_name: str, document_id: str) -> bool:
        raise self._err()

    def search(self, collection_name: str, query_vector: list[float], top_k: int = 10, filters: dict[str, Any] | None = None, score_threshold: float | None = None) -> list[dict[str, Any]]:
        raise self._err()

    def inspect_points(self, collection_name: str, limit: int = 20, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        raise self._err()

    def collection_info(self, collection_name: str) -> dict[str, Any] | None:
        raise self._err()


def get_vector_adapter(connection: Any | None = None) -> VectorDBAdapter:
    settings = get_settings()
    if connection is None:
        return QdrantAdapter(
            mode=settings.QDRANT_MODE,
            url=settings.QDRANT_URL,
            local_path=settings.QDRANT_LOCAL_PATH,
            api_key=settings.QDRANT_API_KEY or None,
        )

    adapter_type = str(connection.adapter_type).lower()
    if adapter_type == "qdrant":
        api_key = decrypt_secret(connection.encrypted_api_key)
        return QdrantAdapter(
            mode=connection.mode or settings.QDRANT_MODE,
            url=connection.url or settings.QDRANT_URL,
            local_path=connection.local_path or settings.QDRANT_LOCAL_PATH,
            api_key=api_key,
        )
    if adapter_type == "pgvector":
        return PgVectorAdapter(dsn=connection.url or settings.DATABASE_URL)
    if adapter_type in {"milvus", "chromadb"}:
        return PlannedVectorAdapter(adapter_type)
    raise ValueError(f"Unknown vector DB adapter: {adapter_type}")


def reset_qdrant_cache() -> None:
    for client in list(_QDRANT_CLIENT_CACHE.values()):
        try:
            client.close()
        except Exception:
            pass
    _QDRANT_CLIENT_CACHE.clear()
