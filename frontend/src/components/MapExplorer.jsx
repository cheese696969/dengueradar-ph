import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { Crosshair, MapPin, Search } from "lucide-react";
import { geocodePhilippines } from "../api/client";
import { CalibrationBanner } from "./CalibrationBanner";

const TIER_INK = {
  Normal: "#15803D",
  "Breeding Watch": "#B45309",
  "Pre-Outbreak Alert": "#C2410C",
  "Active Outbreak / Dispatch 4S": "#B91C1C",
};

export function MapExplorer({
  cities,
  barangays,
  selectedCity,
  selectedBarangay,
  barangayDeck,
  prediction,
  loadingMap,
  loadingPrediction,
  onSelectCity,
  onSelectBarangay,
  onPinDrop,
}) {
  const mapContainerRef = useRef(null);
  const mapRef = useRef(null);
  const barangayLayerRef = useRef(null);
  const pinLayerRef = useRef(null);
  const onPinDropRef = useRef(onPinDrop);
  const onSelectBarangayRef = useRef(onSelectBarangay);

  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    onPinDropRef.current = onPinDrop;
  }, [onPinDrop]);

  useEffect(() => {
    onSelectBarangayRef.current = onSelectBarangay;
  }, [onSelectBarangay]);

  // Initialize Leaflet map once
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;

    const map = L.map(mapContainerRef.current, {
      zoomControl: true,
      attributionControl: true,
    }).setView([12.8797, 121.774], 6);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    setTimeout(() => map.invalidateSize(), 100);

    barangayLayerRef.current = L.layerGroup().addTo(map);
    pinLayerRef.current = L.layerGroup().addTo(map);

    map.on("click", (e) => {
      const { lat, lng } = e.latlng;
      onPinDropRef.current?.({
        lat: Number(lat.toFixed(5)),
        lon: Number(lng.toFixed(5)),
        label: null,
      });
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Debounced Open-Meteo geocoding search
  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults([]);
      setSearchOpen(false);
      return;
    }

    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const res = await geocodePhilippines(q);
        setSearchResults(res.results || []);
        setSearchOpen(true);
      } catch {
        setSearchResults([]);
      } finally {
        setSearching(false);
      }
    }, 300);

    return () => clearTimeout(timer);
  }, [searchQuery]);

  // Render color-coded barangay markers when deck changes
  useEffect(() => {
    const map = mapRef.current;
    const layer = barangayLayerRef.current;
    if (!map || !layer) return;

    layer.clearLayers();
    if (!barangayDeck?.barangays?.length) return;

    const bounds = [];
    for (const b of barangayDeck.barangays) {
      const color = TIER_INK[b.risk_tier] || TIER_INK.Normal;
      const isSelected = selectedBarangay === b.adm4_pcode;

      const marker = L.circleMarker([b.centroid_lat, b.centroid_lon], {
        radius: isSelected ? 9 : b.risk_tier === "Active Outbreak / Dispatch 4S" ? 7.5 : 6,
        color: isSelected ? "#16201D" : "#FFFFFF",
        weight: isSelected ? 2.5 : 1.5,
        fillColor: color,
        fillOpacity: 0.9,
      });

      marker.bindPopup(`
        <div style="min-width: 185px;">
          <div style="font-weight: 700; font-size: 13px; color: #16201D;">${b.adm4_en}</div>
          <div style="font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #52605B; margin-bottom: 6px;">${b.adm4_pcode}</div>
          <div style="font-size: 12px; color: #16201D;">
            Tier: <strong style="color: ${color};">${b.risk_tier}</strong><br/>
            Outbreak Prob: <strong style="font-family: 'JetBrains Mono', monospace;">${b.outbreak_probability_pct.toFixed(1)}%</strong><br/>
            Surge Ratio: <strong style="font-family: 'JetBrains Mono', monospace;">${b.surge_ratio.toFixed(2)}x</strong>
          </div>
        </div>
      `);

      marker.on("click", (ev) => {
        L.DomEvent.stopPropagation(ev);
        onSelectBarangayRef.current?.(b.adm4_pcode);
      });

      marker.addTo(layer);
      bounds.push([b.centroid_lat, b.centroid_lon]);
    }

    // Fit map to city bounds when no pin override is active
    if (!prediction?.is_weather_only_estimate && !selectedBarangay && bounds.length > 0) {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 13 });
    }
  }, [barangayDeck, selectedBarangay, prediction?.is_weather_only_estimate]);

  // Render pin marker + flyTo when prediction resolves
  useEffect(() => {
    const map = mapRef.current;
    const pinLayer = pinLayerRef.current;
    if (!map || !pinLayer || !prediction) return;

    pinLayer.clearLayers();

    if (prediction.snapped_distance_km !== null || prediction.is_weather_only_estimate) {
      const pinColor = prediction.is_weather_only_estimate ? "#B45309" : "#0F5C4C";
      const pinIcon = L.divIcon({
        className: "",
        html: `<div style="width:16px;height:16px;border-radius:9999px;background:${pinColor};border:2.5px solid #FFFFFF;box-shadow:0 1px 4px rgba(22,32,29,0.4);"></div>`,
        iconSize: [16, 16],
        iconAnchor: [8, 8],
      });

      const pin = L.marker([prediction.resolved_lat, prediction.resolved_lon], {
        icon: pinIcon,
      }).addTo(pinLayer);

      pin.bindPopup(`
        <div style="min-width: 180px;">
          <div style="font-weight: 700; font-size: 13px; color: #16201D;">${prediction.resolved_name}</div>
          <div style="font-size: 11px; color: #52605B; margin-top: 2px;">
            ${prediction.is_weather_only_estimate ? "Weather-Only Estimate" : "Snapped Calibrated Barangay"}
          </div>
        </div>
      `);

      map.flyTo([prediction.resolved_lat, prediction.resolved_lon], 13, { duration: 0.6 });
    } else if (selectedBarangay) {
      map.flyTo([prediction.resolved_lat, prediction.resolved_lon], 14, { duration: 0.6 });
    }
  }, [prediction, selectedBarangay]);

  const handleChooseSearchResult = (item) => {
    const label = [item.name, item.admin2, item.admin1].filter(Boolean).join(", ");
    setSearchQuery(label);
    setSearchOpen(false);
    onPinDrop({
      lat: item.latitude,
      lon: item.longitude,
      label,
    });
  };

  const tierCounts = barangayDeck?.tier_counts || {};

  return (
    <section className="bg-[#FFFFFF] border border-[#E2DFD7] rounded-lg overflow-hidden flex flex-col">
      {/* Toolbar Header */}
      <div className="p-4 border-b border-[#E2DFD7] space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-sm font-semibold uppercase tracking-[0.04em] text-[#16201D]">
              Cartographic Surveillance Explorer
            </h2>
            <p className="text-xs text-[#52605B]">
              Search any Philippine municipality, choose a calibrated CCHAIN city, or click the map to drop a pin.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 font-mono-tabular text-[11px] text-[#52605B] bg-[#EFECE4] border border-[#E2DFD7] rounded px-2 py-1">
            <Crosshair className="w-3.5 h-3.5 text-[#0F5C4C]" />
            3.0 km Snap Radius
          </span>
        </div>

        {/* Controls Grid: Search Autocomplete + City Selector + Barangay Zoom */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
          {/* Autocomplete Search */}
          <div className="md:col-span-5 relative">
            <label
              htmlFor="ph-geocode-search"
              className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#52605B] mb-1"
            >
              Search Philippine Place
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-[#52605B] absolute left-2.5 top-2.5 pointer-events-none" />
              <input
                id="ph-geocode-search"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onFocus={() => searchResults.length > 0 && setSearchOpen(true)}
                placeholder="e.g. Taytay, Rizal or Navotas..."
                className="w-full rounded border border-[#E2DFD7] bg-[#FFFFFF] pl-8 pr-3 py-1.5 text-sm text-[#16201D] placeholder:text-[#52605B]/60 focus:outline-none focus:border-[#0F5C4C] transition-colors duration-150"
              />
            </div>

            {searchOpen && (
              <div className="absolute left-0 right-0 mt-1 bg-[#FFFFFF] border border-[#E2DFD7] rounded shadow-sm z-30 max-h-60 overflow-y-auto">
                {searching ? (
                  <div className="px-3 py-2 text-xs text-[#52605B]">Searching Open-Meteo PH...</div>
                ) : searchResults.length === 0 ? (
                  <div className="px-3 py-2 text-xs text-[#52605B]">No Philippine matches found.</div>
                ) : (
                  searchResults.map((item, idx) => (
                    <button
                      key={`${item.name}-${item.latitude}-${idx}`}
                      type="button"
                      onClick={() => handleChooseSearchResult(item)}
                      className="w-full text-left px-3 py-2 border-b last:border-b-0 border-[#E2DFD7] hover:bg-[#F6F5F0] transition-colors duration-150 flex items-start justify-between gap-2"
                    >
                      <div>
                        <div className="text-xs font-semibold text-[#16201D] flex items-center gap-1">
                          <MapPin className="w-3 h-3 text-[#0F5C4C] shrink-0" />
                          <span>{item.name}</span>
                        </div>
                        <div className="text-[11px] text-[#52605B]">
                          {[item.admin2, item.admin1].filter(Boolean).join(", ") || "Philippines"}
                        </div>
                      </div>
                      <span className="font-mono-tabular text-[10px] text-[#52605B] shrink-0 mt-0.5">
                        {item.latitude.toFixed(2)}, {item.longitude.toFixed(2)}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {/* 12 Calibrated CCHAIN Cities */}
          <div className="md:col-span-4">
            <label
              htmlFor="cchain-city-select"
              className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#52605B] mb-1"
            >
              Calibrated CCHAIN City
            </label>
            <select
              id="cchain-city-select"
              value={selectedCity}
              onChange={(e) => onSelectCity(e.target.value)}
              className="w-full rounded border border-[#E2DFD7] bg-[#FFFFFF] px-2.5 py-1.5 text-sm text-[#16201D] focus:outline-none focus:border-[#0F5C4C] transition-colors duration-150"
            >
              {cities.length === 0 && <option value="">Loading cities...</option>}
              {cities.map((c) => (
                <option key={c.adm3_pcode} value={c.adm3_pcode}>
                  {c.adm3_en} ({c.barangay_count} brgys)
                </option>
              ))}
            </select>
          </div>

          {/* Barangay Zoom Dropdown */}
          <div className="md:col-span-3">
            <label
              htmlFor="cchain-brgy-select"
              className="block text-[11px] font-semibold uppercase tracking-[0.06em] text-[#52605B] mb-1"
            >
              Barangay Zoom
            </label>
            <select
              id="cchain-brgy-select"
              value={selectedBarangay}
              onChange={(e) => onSelectBarangay(e.target.value)}
              className="w-full rounded border border-[#E2DFD7] bg-[#FFFFFF] px-2.5 py-1.5 text-sm text-[#16201D] focus:outline-none focus:border-[#0F5C4C] transition-colors duration-150"
            >
              <option value="">Citywide Overview</option>
              {barangays.map((b) => (
                <option key={b.adm4_pcode} value={b.adm4_pcode}>
                  {b.adm4_en}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Calibration & Proximity Snap Banner */}
        <CalibrationBanner prediction={prediction} loading={loadingPrediction} />
      </div>

      {/* Leaflet Canvas */}
      <div className="relative">
        <div ref={mapContainerRef} className="w-full h-[460px]" />
        {loadingMap && (
          <div className="absolute top-3 right-3 z-20 bg-[#FFFFFF] border border-[#E2DFD7] rounded px-3 py-1.5 text-xs font-medium text-[#16201D]">
            Scoring city barangays...
          </div>
        )}
      </div>

      {/* Bottom Tabular Legend & Barangay Tier Distribution Strip */}
      <div className="bg-[#EFECE4] border-t border-[#E2DFD7] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          {[
            { label: "Normal", color: "#15803D", count: tierCounts["Normal"] ?? 0 },
            { label: "Breeding Watch", color: "#B45309", count: tierCounts["Breeding Watch"] ?? 0 },
            { label: "Pre-Outbreak Alert", color: "#C2410C", count: tierCounts["Pre-Outbreak Alert"] ?? 0 },
            {
              label: "Active Outbreak / Dispatch 4S",
              color: "#B91C1C",
              count: tierCounts["Active Outbreak / Dispatch 4S"] ?? 0,
            },
          ].map((item) => (
            <div key={item.label} className="inline-flex items-center gap-1.5">
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: item.color }}
              />
              <span className="text-[#52605B]">{item.label}:</span>
              <span className="font-mono-tabular font-semibold text-[#16201D]">{item.count}</span>
            </div>
          ))}
        </div>
        <span className="text-[11px] text-[#52605B]">
          Click any barangay marker or click open terrain to drop a pin
        </span>
      </div>
    </section>
  );
}
