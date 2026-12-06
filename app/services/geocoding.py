"""Async Open-Meteo geocoding client restricted to the Philippines."""

from __future__ import annotations

import httpx

from app.schemas.locations import GeocodeCandidate

OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


async def search_ph_places(
    query: str,
    count: int = 8,
    client: httpx.AsyncClient | None = None,
) -> list[GeocodeCandidate]:
    """Search Philippine places via Open-Meteo Geocoding API."""
    q = query.strip()
    if len(q) < 2:
        return []

    params = {
        "name": q,
        "count": count,
        "language": "en",
        "format": "json",
        "countryCode": "PH",
    }

    if client is not None:
        resp = await client.get(OPEN_METEO_GEOCODE_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
    else:
        async with httpx.AsyncClient(timeout=15.0) as tmp_client:
            resp = await tmp_client.get(OPEN_METEO_GEOCODE_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

    results = payload.get("results") or []
    return [
        GeocodeCandidate(
            name=str(item["name"]),
            admin1=item.get("admin1"),
            admin2=item.get("admin2"),
            latitude=float(item["latitude"]),
            longitude=float(item["longitude"]),
        )
        for item in results
        if "name" in item and "latitude" in item and "longitude" in item
    ]
