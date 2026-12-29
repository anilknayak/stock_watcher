"""Firestore access for the refresh job, plus an in-memory cache for downloads.

The browser reads and writes Firestore itself (see firestore.rules). The job reads your list
and saves what it computed. Big results are stored as one JSON string, which keeps them
readable in a single request and clear of Firestore's per-document index limits.
"""
import hashlib
import json
import os
import time
from functools import lru_cache

from google.cloud import firestore

from .seeds import SEED_DEPENDENCIES

_cache: dict[str, tuple[float, object]] = {}


@lru_cache(maxsize=1)
def client() -> firestore.Client:
    return firestore.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT"))


def doc_id(*parts: str) -> str:
    """A safe, stable document id (names may contain characters Firestore ids cannot)."""
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def init() -> None:
    """Load the starter links once, so links you delete stay deleted."""
    marker = client().collection("meta").document("seeded")
    if marker.get().exists:
        return
    batch = client().batch()
    for parent, links in SEED_DEPENDENCIES.items():
        for symbol, name, category, relationship in links:
            ref = client().collection("dependencies").document(doc_id(parent, symbol))
            batch.set(ref, {"parent_key": parent, "symbol": symbol, "name": name,
                            "category": category, "relationship": relationship,
                            "origin": "starter"})
    batch.set(marker, {"at": firestore.SERVER_TIMESTAMP})
    batch.commit()


def read_all(collection: str) -> list[dict]:
    return [{**s.to_dict(), "id": s.id} for s in client().collection(collection).stream()]


def read(collection: str, document: str) -> dict | None:
    snapshot = client().collection(collection).document(document).get()
    return snapshot.to_dict() if snapshot.exists else None


def update(collection: str, document: str, values: dict) -> None:
    client().collection(collection).document(document).update(values)


def publish(collection: str, document: str, payload) -> None:
    client().collection(collection).document(document).set({
        "json": json.dumps(payload, separators=(",", ":"), allow_nan=False),
        "updated": firestore.SERVER_TIMESTAMP,
    })


def prune(collection: str, keep: set[str]) -> None:
    """Delete results belonging to companies no longer in the list."""
    for ref in client().collection(collection).list_documents():
        if ref.id not in keep:
            ref.delete()


def cached(key: str, ttl: float, loader):
    """Return a cached value, or load it, so one run never downloads the same thing twice."""
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < ttl:
        return entry[1]
    value = loader()
    if value:  # do not cache empty results from a flaky source
        _cache[key] = (time.time(), value)
    return value
