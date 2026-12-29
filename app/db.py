"""Storage in Firestore, plus an in-memory cache for downloaded prices and news.

Locally the Firestore emulator is used (FIRESTORE_EMULATOR_HOST), so development never
touches the deployed data.
"""
import hashlib
import os
import time
from functools import lru_cache

from google.api_core.exceptions import AlreadyExists
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from .seeds import SEED_DEPENDENCIES

CACHE_LIMIT = 600
_cache: dict[str, tuple[float, object]] = {}


@lru_cache(maxsize=1)
def client() -> firestore.Client:
    return firestore.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT"))


def doc_id(*parts: str) -> str:
    """A safe, stable document id (names may contain characters Firestore ids cannot)."""
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:20]


def _link(parent: str, symbol: str, name: str, category: str, relationship: str,
          origin: str) -> dict:
    return {"parent_key": parent, "symbol": symbol, "name": name, "category": category,
            "relationship": relationship, "origin": origin}


def init() -> None:
    """Load the starter links once, so links you delete stay deleted."""
    marker = client().collection("meta").document("seeded")
    if marker.get().exists:
        return
    batch = client().batch()
    for parent, links in SEED_DEPENDENCIES.items():
        for link in links:
            ref = client().collection("dependencies").document(doc_id(parent, link[0]))
            batch.set(ref, _link(parent, *link, origin="starter"))
    batch.set(marker, {"at": firestore.SERVER_TIMESTAMP})
    batch.commit()


def _with_id(snapshot) -> dict:
    return {"id": snapshot.id, **snapshot.to_dict()}


def list_companies() -> list[dict]:
    rows = [_with_id(s) for s in client().collection("companies").stream()]
    return sorted(rows, key=lambda r: r["name"].lower())


def get_company(company_id: str) -> dict | None:
    snapshot = client().collection("companies").document(company_id).get()
    return _with_id(snapshot) if snapshot.exists else None


def add_company(record: dict) -> dict | None:
    """Returns None if the company is already in the list."""
    ref = client().collection("companies").document(doc_id(record["key"]))
    try:
        ref.create(record)
    except AlreadyExists:
        return None
    return {"id": ref.id, **record}


def remove_company(company_id: str) -> None:
    client().collection("companies").document(company_id).delete()


def list_links(parent_key: str) -> list[dict]:
    query = client().collection("dependencies").where(
        filter=FieldFilter("parent_key", "==", parent_key))
    return sorted((_with_id(s) for s in query.stream()),
                  key=lambda r: (r["category"], r["name"]))


def save_link(parent: str, symbol: str, name: str, category: str, relationship: str) -> None:
    ref = client().collection("dependencies").document(doc_id(parent, symbol))
    ref.set(_link(parent, symbol, name, category, relationship, origin="user"))


def remove_link(link_id: str) -> None:
    client().collection("dependencies").document(link_id).delete()


def cached(key: str, ttl: float, loader):
    """Return a cached value, or load it. Falls back to stale data if the load fails."""
    entry = _cache.get(key)
    if entry and time.time() - entry[0] < ttl:
        return entry[1]
    try:
        value = loader()
    except Exception:
        if entry:
            return entry[1]
        raise
    if value:  # do not cache empty results from a flaky source
        if len(_cache) >= CACHE_LIMIT:
            _cache.pop(next(iter(_cache)), None)
        _cache[key] = (time.time(), value)
    return value
