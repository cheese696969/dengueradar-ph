"""Location listing and Philippine geocoding endpoints."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

from app.schemas.locations import (
    GeocodeResponse,
    LocationDetail,
    LocationsResponse,
    LocationSummary,
)
from app.services.geocoding import search_ph_places

router = APIRouter(tags=["locations"])


@router.get("/locations", response_model=LocationsResponse)
async def get_locations(
    request: Request,
    adm3_pcode: str | None = Query(
        default=None,
        description="Optional city adm3_pcode to include its barangays.",
    ),
) -> LocationsResponse:
    state = request.app.state
    cities_out = [
        LocationSummary(
            adm3_pcode=c["adm3_pcode"],
            adm1_en=c["adm1_en"],
            adm2_en=c["adm2_en"],
            adm3_en=c["adm3_en"],
            centroid_lat=c["centroid_lat"],
            centroid_lon=c["centroid_lon"],
            pop_count_total=c["pop_count_total"],
            brgy_total_area=c["brgy_total_area"],
            barangay_count=c["barangay_count"],
            has_barangay_zoom=c["has_barangay_zoom"],
        )
        for c in sorted(state.cities.values(), key=lambda x: x["adm3_en"])
    ]

    barangays_out: list[LocationDetail] = []
    if adm3_pcode is not None:
        if adm3_pcode not in state.cities:
            raise HTTPException(status_code=404, detail=f"Unknown adm3_pcode: {adm3_pcode}")
        for b in sorted(state.barangays_by_city[adm3_pcode], key=lambda x: x["adm4_en"]):
            barangays_out.append(
                LocationDetail(
                    adm3_pcode=b["adm3_pcode"],
                    adm4_pcode=b["adm4_pcode"],
                    adm1_en=b["adm1_en"],
                    adm2_en=b["adm2_en"],
                    adm3_en=b["adm3_en"],
                    adm4_en=b["adm4_en"],
                    centroid_lat=b["centroid_lat"],
                    centroid_lon=b["centroid_lon"],
                    pop_count_total=b["pop_count_total"],
                    brgy_total_area=b["brgy_total_area"],
                    has_barangay_zoom=False,
                    pop_density=round(b["pop_density"], 4),
                    brgy_distance_to_coast=b["brgy_distance_to_coast"],
                    brgy_is_coastal=b["brgy_is_coastal"],
                    google_bldgs_density=b["google_bldgs_density"],
                    google_bldgs_pct_built_up_area=b["google_bldgs_pct_built_up_area"],
                    google_bldgs_count=b.get("google_bldgs_count"),
                    baseline_mean=b["baseline_mean"],
                    baseline_std=b["baseline_std"],
                    baseline_q75=b["baseline_q75"],
                )
            )

    return LocationsResponse(
        cities=cities_out,
        selected_adm3_pcode=adm3_pcode,
        barangays=barangays_out,
    )


@router.get("/geocode", response_model=GeocodeResponse)
async def geocode_ph(
    request: Request,
    q: str = Query(..., min_length=2, description="Philippine place name to search."),
) -> GeocodeResponse:
    try:
        candidates = await search_ph_places(
            q,
            client=request.app.state.http_client,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Open-Meteo geocoding error: {exc}") from exc

    return GeocodeResponse(query=q, results=candidates)
