import json
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.redis_client import get_redis_client


POPULAR_SEARCHES: List[Tuple[str, str, str]] = [
    ("NYC", "LON", "2024-10-01"),
    ("SFO", "LAX", "2024-10-05"),
    ("NYC", "PAR", "2024-10-03"),
]


SEARCH_CACHE_TTL_SECONDS = 300


def _build_search_key(origin: str, destination: str, date: str) -> str:
    return f"flights_search:{origin}:{destination}:{date}"


def get_cached_search_results(origin: str, destination: str, date: str) -> Optional[List[Dict[str, Any]]]:
    client = get_redis_client()
    key = _build_search_key(origin, destination, date)
    raw = client.get(key)
    if raw is None:
        return None
    data = json.loads(raw)
    return data


def set_cached_search_results(origin: str, destination: str, date: str, results: List[Dict[str, Any]]) -> None:
    client = get_redis_client()
    key = _build_search_key(origin, destination, date)
    value = json.dumps(results)
    client.set(key, value, ex=SEARCH_CACHE_TTL_SECONDS)


def prewarm_popular_searches() -> None:
    from app.models.models import search_flights

    client = get_redis_client()
    pipe = client.pipeline(transaction=False)
    queued = 0
    for origin, destination, date in POPULAR_SEARCHES:
        key = _build_search_key(origin, destination, date)
        if client.exists(key):
            continue
        results = search_flights(origin, destination, date)
        value = json.dumps([flight.dict() for flight in results])
        pipe.set(key, value, ex=SEARCH_CACHE_TTL_SECONDS)
        queued += 1
    if queued:
        pipe.execute()


PRICE_ALERTS_KEY = "price_alerts"


def _alert_id(alert: Dict[str, Any]) -> str:
    existing = alert.get("id")
    if existing:
        return str(existing)
    return f"{alert['user_id']}:{alert['origin']}:{alert['destination']}:{alert['date']}"


def get_all_price_alerts() -> List[Dict[str, Any]]:
    client = get_redis_client()
    raws = client.hvals(PRICE_ALERTS_KEY)
    return [json.loads(raw) for raw in raws]


def add_price_alert(alert: Dict[str, Any]) -> None:
    client = get_redis_client()
    alert_id = _alert_id(alert)
    payload = dict(alert)
    payload["id"] = alert_id
    client.hset(PRICE_ALERTS_KEY, alert_id, json.dumps(payload))
