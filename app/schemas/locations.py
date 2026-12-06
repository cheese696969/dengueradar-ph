"""Location, health, and geocoding Pydantic schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    models_loaded: bool
    cities_count: int
    barangays_count: int
    feature_count: int


class LocationSummary(BaseModel):
    adm3_pcode: str
    adm4_pcode: str | None = None
    adm1_en: str
    adm2_en: str
    adm3_en: str
    adm4_en: str | None = None
    centroid_lat: float
    centroid_lon: float
    pop_count_total: float | None = None
    brgy_total_area: float
    barangay_count: int | None = None
    has_barangay_zoom: bool = True


class LocationDetail(LocationSummary):
    pop_density: float
    brgy_distance_to_coast: float
    brgy_is_coastal: float
    google_bldgs_density: float
    google_bldgs_pct_built_up_area: float
    google_bldgs_count: float | None = None
    baseline_mean: float | None = None
    baseline_std: float | None = None
    baseline_q75: float | None = None


class LocationsResponse(BaseModel):
    cities: list[LocationSummary]
    selected_adm3_pcode: str | None = None
    barangays: list[LocationDetail] = Field(default_factory=list)


class GeocodeCandidate(BaseModel):
    name: str
    admin1: str | None = None
    admin2: str | None = None
    latitude: float
    longitude: float


class GeocodeResponse(BaseModel):
    query: str
    results: list[GeocodeCandidate] = Field(default_factory=list)
