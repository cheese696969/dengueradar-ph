import { AlertTriangle, CheckCircle2, Crosshair } from "lucide-react";

export function CalibrationBanner({ prediction, loading = false, compact = false }) {
  if (loading && !prediction) {
    return (
      <div className="border border-[#E2DFD7] border-l-4 border-l-[#0F5C4C] bg-[#EFECE4] rounded px-3 py-2.5 text-xs text-[#52605B]">
        Resolving Open-Meteo telemetry and spatial calibration...
      </div>
    );
  }

  if (!prediction) {
    return (
      <div className="border border-[#E2DFD7] border-l-4 border-l-[#C9C4B8] bg-[#EFECE4] rounded px-3 py-2.5 text-xs text-[#52605B]">
        Select a calibrated CCHAIN city or drop a pin anywhere in the Philippines.
      </div>
    );
  }

  const isWeatherOnly = prediction.is_weather_only_estimate;
  const modeLabel =
    prediction.prediction_mode === "calibrated_barangay"
      ? "CALIBRATED BARANGAY MODEL"
      : prediction.prediction_mode === "calibrated_city"
      ? "CALIBRATED CITY MODEL"
      : "WEATHER-ONLY ESTIMATE (NO LOCAL HISTORICAL BASELINE)";

  if (isWeatherOnly) {
    return (
      <div className="border border-[#FDE68A] border-l-4 border-l-[#B45309] bg-[#FEF8EC] rounded px-3.5 py-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-[#B45309] font-semibold text-xs tracking-wide">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{modeLabel}</span>
          </div>
          <span className="font-mono-tabular text-[11px] text-[#B45309]">
            {prediction.resolved_lat.toFixed(4)}°N, {prediction.resolved_lon.toFixed(4)}°E
          </span>
        </div>
        <p className="mt-1 text-xs text-[#52605B] leading-relaxed">
          Location is{" "}
          <span className="font-mono-tabular font-semibold text-[#16201D]">
            {prediction.snapped_distance_km?.toFixed(2)} km
          </span>{" "}
          from the nearest calibrated Project CCHAIN barangay (&gt; 3.0 km snap radius). Live Open-Meteo
          telemetry is paired with median CCHAIN spatial defaults.
        </p>
      </div>
    );
  }

  return (
    <div className="border border-[#B7D8CF] border-l-4 border-l-[#0F5C4C] bg-[#E9F3F0] rounded px-3.5 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[#0F5C4C] font-semibold text-xs tracking-wide">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{modeLabel}</span>
        </div>
        <span className="font-mono-tabular text-[11px] text-[#0F5C4C] bg-white/80 border border-[#B7D8CF] rounded px-1.5 py-0.5">
          {prediction.pcode}
        </span>
      </div>

      {!compact && (
        <p className="mt-1 text-xs text-[#52605B] leading-relaxed">
          {prediction.snapped_distance_km !== null && prediction.snapped_distance_km !== undefined ? (
            <span className="inline-flex items-center gap-1 text-[#16201D] font-medium">
              <Crosshair className="w-3.5 h-3.5 text-[#0F5C4C] shrink-0" />
              Snapped{" "}
              <span className="font-mono-tabular font-semibold">
                {prediction.snapped_distance_km.toFixed(2)} km
              </span>{" "}
              to nearest calibrated barangay: <strong>{prediction.resolved_name}</strong>.{" "}
            </span>
          ) : null}
          Local WorldPop population density and Google Open Buildings footprints active.
        </p>
      )}
    </div>
  );
}
