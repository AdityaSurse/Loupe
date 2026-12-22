"""ChromaDB vector index storing timestamped transcript chunks and frame captions."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loupe.eyes.video.caption import FrameCaption
from loupe.eyes.video.ingest import VideoArtifact, format_screen_timestamp, format_spoken_timestamp

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class HashingEmbeddingFunction:
    """Lightweight deterministic offline embedding function compatible with ChromaDB."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "loupe-hashing"

    @staticmethod
    def is_legacy() -> bool:
        return False

    @staticmethod
    def default_space() -> str:
        return "l2"

    @staticmethod
    def supported_spaces() -> list[str]:
        return ["l2", "cosine", "ip"]

    def get_config(self) -> dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> HashingEmbeddingFunction:
        return HashingEmbeddingFunction(dim=int(config.get("dim", 128)))

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in _TOKEN_RE.findall(text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: list[str]) -> list[list[float]]:
        return [self._embed_one(doc) for doc in input]

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self(input)


@dataclass(frozen=True, slots=True)
class VideoHit:
    """One ranked match returned from the video ChromaDB index."""

    text: str
    kind: str  # "transcript" | "caption"
    start: float
    end: float
    distance: float

    @property
    def spoken_timestamp(self) -> str:
        return format_spoken_timestamp(self.start)

    @property
    def screen_timestamp(self) -> str:
        return format_screen_timestamp(self.start)


class VideoIndex:
    """Persistent ChromaDB collection scoped to a single cached video."""

    def __init__(
        self,
        persist_dir: str | Path,
        video_id: str,
        *,
        embedding_function: Any | None = None,
    ) -> None:
        import chromadb

        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.video_id = video_id
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._embedding_fn = embedding_function or HashingEmbeddingFunction()
        self._collection = self._client.get_or_create_collection(
            name=f"loupe_video_{video_id}",
            embedding_function=self._embedding_fn,
        )

    @property
    def count(self) -> int:
        return int(self._collection.count())

    def index_video(
        self,
        artifact: VideoArtifact,
        captions: list[FrameCaption] | None = None,
    ) -> int:
        """Upsert transcript chunks and frame captions with timestamp metadata."""
        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict[str, Any]] = []

        for idx, chunk in enumerate(artifact.transcript):
            if not chunk.text.strip():
                continue
            ids.append(f"tr_{idx}")
            docs.append(chunk.text)
            metas.append(
                {
                    "kind": "transcript",
                    "start": float(chunk.start),
                    "end": float(chunk.end),
                }
            )

        for idx, cap in enumerate(captions or []):
            if not cap.caption.strip():
                continue
            ids.append(f"cap_{idx}")
            docs.append(cap.caption)
            metas.append(
                {
                    "kind": "caption",
                    "start": float(cap.timestamp),
                    "end": float(cap.timestamp),
                }
            )

        if ids:
            self._collection.upsert(ids=ids, documents=docs, metadatas=metas)
        return len(ids)

    def search(self, query: str, *, n_results: int = 5) -> list[VideoHit]:
        """Semantic search over indexed transcript chunks and frame captions."""
        if self.count == 0:
            return []
        limit = min(n_results, self.count)
        res = self._collection.query(query_texts=[query], n_results=limit)
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        hits: list[VideoHit] = []
        for doc, meta, dist in zip(docs, metas, dists, strict=True):
            hits.append(
                VideoHit(
                    text=str(doc),
                    kind=str(meta.get("kind", "transcript")),
                    start=float(meta.get("start", 0.0)),
                    end=float(meta.get("end", meta.get("start", 0.0))),
                    distance=float(dist),
                )
            )
        return hits

    def items_in_range(
        self,
        start: float = 0.0,
        end: float | None = None,
    ) -> list[VideoHit]:
        """Return all indexed transcript/caption items overlapping ``[start, end]`` sorted."""
        if self.count == 0:
            return []
        data = self._collection.get(include=["documents", "metadatas"])
        docs = data.get("documents") or []
        metas = data.get("metadatas") or []
        items: list[VideoHit] = []
        for doc, meta in zip(docs, metas, strict=True):
            s = float(meta.get("start", 0.0))
            e = float(meta.get("end", s))
            if e < start:
                continue
            if end is not None and s > end:
                continue
            items.append(
                VideoHit(
                    text=str(doc),
                    kind=str(meta.get("kind", "transcript")),
                    start=s,
                    end=e,
                    distance=0.0,
                )
            )
        items.sort(key=lambda h: (h.start, h.kind))
        return items
