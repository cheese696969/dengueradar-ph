import { Check, Download, Navigation, RotateCcw, Sliders } from "lucide-react";
import { CalibrationBanner } from "./CalibrationBanner";
import { InfoTooltip } from "./InfoTooltip";

const TIER_BADGE = {
  Normal: "bg-[#ECFDF3] text-[#15803D] border-[#BBF7D0]",
  "Breeding Watch": "bg-[#FEF8EC] text-[#B45309] border-[#FDE68A]",
  "Pre-Outbreak Alert": "bg-[#FFF3EB] text-[#C2410C] border-[#FDBA74]",
  "Active Outbreak / Dispatch 4S": "bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]",
};

const TRAFFIC_DOT = {
  green: "bg-[#15803D]",
  yellow: "bg-[#B45309]",
  orange: "bg-[#C2410C]",
  red: "bg-[#B91C1C]",
};

function SectionHeader({ number, title, provenance }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
      <h3 className="font-display text-xs font-semibold uppercase tracking-[0.06em] text-[#16201D]">
        {number} · {title}
      </h3>
      <span className="font-mono-tabular text-[10px] uppercase tracking-[0.06em] text-[#52605B] bg-[#EFECE4] border border-[#E2DFD7] rounded px-1.5 py-0.5">
        {provenance}
      </span>
    </div>
  );
}

export function EpidemiologicalDossier({
  prediction,
  loadingPrediction,
  selectedCityObj,
  selectedBarangayObj,
  whatIfDeltas,
  onChangeWhatIf,
  onRunWhatIf,
  onResetWhatIf,
  teamsCount,
  onChangeTeamsCount,
  dispatchData,
  loadingDispatch,
  onRunDispatch,
  onExportDispatchCsv,
  onSelectBarangay,
  nearestCityObj,
  onJumpToNearestCity,
}) {
  const activeSpatial = selectedBarangayObj || selectedCityObj;
  const isWeatherOnly = Boolean(prediction?.is_weather_only_estimate);
  const wx = prediction?.weather_summary;
  const adv = prediction?.resident_advisory;
  const tierBadgeClass =
    TIER_BADGE[prediction?.risk_tier] || "bg-[#EFECE4] text-[#16201D] border-[#E2DFD7]";

  const maxAbsDriver = Math.max(
    ...(prediction?.top_drivers?.map((d) => Math.abs(d.contribution)) || [0.1]),
    0.1
  );

  return (
    <aside className="bg-[#FFFFFF] border border-[#E2DFD7] rounded-lg overflow-hidden flex flex-col">
      {/* Dossier Top Bar & Calibration Status Mirror */}
      <div className="p-4 border-b border-[#E2DFD7] space-y-3 bg-[#FFFFFF]">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#52605B]">
              Epidemiological Field Dossier
            </div>
            <h2 className="font-display text-xl font-bold text-[#16201D] mt-0.5">
              {prediction ? prediction.resolved_name : "Awaiting Location Selection"}
            </h2>
          </div>
          {prediction && (
            <span
              className={`font-mono-tabular text-xs font-semibold px-2.5 py-1 rounded border shrink-0 ${tierBadgeClass}`}
            >
              {prediction.risk_tier}
            </span>
          )}
        </div>

        <CalibrationBanner prediction={prediction} loading={loadingPrediction} compact />

        {prediction && (
          <div className="grid grid-cols-3 border border-[#E2DFD7] rounded bg-[#F6F5F0] divide-x divide-[#E2DFD7] text-xs">
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">
                <InfoTooltip
                  label="PROB"
                  text="Estimated likelihood (0–100%) from our Logistic Regression model that dengue cases will exceed this location's historical outbreak threshold over the coming month, driven by trailing rainfall, warmth, and humidity."
                />
              </div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5 text-sm">
                {prediction.outbreak_probability_pct.toFixed(1)}%
              </div>
            </div>
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">
                <InfoTooltip
                  label="SURGE"
                  text="Projected monthly case volume divided by this location's historical monthly average (1.00x = normal baseline; >1.50x = elevated surge above historical norms)."
                />
              </div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5 text-sm">
                {prediction.surge_ratio.toFixed(2)}x
              </div>
            </div>
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">
                <InfoTooltip
                  label="ANCHOR"
                  text="Reference date (Asia/Manila). All weather features are computed strictly from the 60 days prior to this date plus the 14-day Open-Meteo outlook—no future case data is used."
                />
              </div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5 text-sm">
                {wx?.anchor_date}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* SECTION 01: Live Environmental & Spatial Readout */}
      <section className="p-4 border-b border-[#E2DFD7] space-y-3">
        <SectionHeader
          number="01"
          title="Environmental & Spatial Readout"
          provenance="OPEN-METEO + WORLDPOP TELEMETRY"
        />

        {prediction && wx ? (
          <div className="space-y-2.5">
            {/* Live Open-Meteo Weather Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 border border-[#E2DFD7] rounded bg-[#F6F5F0] divide-y sm:divide-y-0 sm:divide-x divide-[#E2DFD7] text-xs">
              <div className="px-2.5 py-2">
                <div className="text-[10px] uppercase tracking-[0.05em] text-[#52605B]">
                  <InfoTooltip
                    label="60d Rain"
                    text="Cumulative precipitation over the past 60 days. Captures multi-week standing water accumulation for mosquito breeding."
                  />
                </div>
                <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                  {wx.pr_sum_60d.toFixed(1)} mm
                </div>
              </div>
              <div className="px-2.5 py-2">
                <div className="text-[10px] uppercase tracking-[0.05em] text-[#52605B]">
                  <InfoTooltip
                    label="30d Temp"
                    text="Trailing 30-day mean daily temperature. Temperatures between 25°C and 32°C accelerate Aedes aegypti survival and viral incubation."
                  />
                </div>
                <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                  {wx.tave_mean_30d.toFixed(1)}°C
                </div>
              </div>
              <div className="px-2.5 py-2">
                <div className="text-[10px] uppercase tracking-[0.05em] text-[#52605B]">
                  <InfoTooltip
                    label="30d RH"
                    text="Trailing 30-day mean relative humidity. Sustained humidity >= 75% extends adult mosquito lifespan."
                  />
                </div>
                <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                  {wx.rh_mean_30d.toFixed(1)}%
                </div>
              </div>
              <div className="px-2.5 py-2">
                <div className="text-[10px] uppercase tracking-[0.05em] text-[#52605B]">
                  <InfoTooltip
                    label="14d Fcst"
                    text="Open-Meteo 14-day forward rainfall outlook and count of heavy-rain days (>= 10 mm)."
                  />
                </div>
                <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                  {wx.forecast_14d_pr_sum.toFixed(0)} mm ({wx.forecast_14d_heavy_rain_days}d)
                </div>
              </div>
            </div>

            {/* Local Spatial & Exposure Strip */}
            <div className="border border-[#E2DFD7] rounded bg-[#FFFFFF] p-2.5 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-semibold uppercase tracking-[0.06em] text-[#52605B]">
                  Spatial &amp; Exposure Profile
                </span>
                {isWeatherOnly ? (
                  <span className="font-mono-tabular text-[10px] px-1.5 py-0.5 rounded border border-[#FDE68A] bg-[#FEF8EC] text-[#B45309]">
                    Median Baseline Default
                  </span>
                ) : (
                  <span className="font-mono-tabular text-[10px] px-1.5 py-0.5 rounded border border-[#B7D8CF] bg-[#E9F3F0] text-[#0F5C4C]">
                    Local CCHAIN Footprint
                  </span>
                )}
              </div>

              {!isWeatherOnly && activeSpatial ? (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  <div>
                    <div className="text-[10px] text-[#52605B]">
                      <InfoTooltip
                        label="Population"
                        text="WorldPop 2020 residential population estimate for this administrative unit."
                      />
                    </div>
                    <div className="font-mono-tabular font-medium text-[#16201D]">
                      {Math.round(activeSpatial.pop_count_total || 0).toLocaleString()}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#52605B]">
                      <InfoTooltip
                        label="Density"
                        text="Residents per square kilometer. Higher density increases human-vector contact rates."
                      />
                    </div>
                    <div className="font-mono-tabular font-medium text-[#16201D]">
                      {Math.round(
                        activeSpatial.pop_density ??
                          (activeSpatial.pop_count_total || 0) /
                            (activeSpatial.brgy_total_area || 1)
                      ).toLocaleString()}
                      /km²
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#52605B]">
                      <InfoTooltip
                        label="Land Area"
                        text="Total administrative land area in square kilometers."
                      />
                    </div>
                    <div className="font-mono-tabular font-medium text-[#16201D]">
                      {Number(activeSpatial.brgy_total_area || 0).toFixed(2)} km²
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-[#52605B]">
                      <InfoTooltip
                        label="Built-Up / Coast"
                        text="Google Open Buildings built-up area share (%) and distance to nearest coastline."
                      />
                    </div>
                    <div className="font-mono-tabular font-medium text-[#16201D]">
                      {selectedBarangayObj
                        ? `${Number(selectedBarangayObj.google_bldgs_pct_built_up_area || 0).toFixed(1)}% · ${(Number(selectedBarangayObj.brgy_distance_to_coast || 0) / 1000).toFixed(1)}km`
                        : `${selectedCityObj?.barangay_count || 0} brgys`}
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-[11px] text-[#52605B]">
                  Outside calibrated CCHAIN boundaries; using median city spatial density, built-up
                  share, and coastal defaults.
                </p>
              )}
            </div>

            {/* Projected Monthly Volume Strip */}
            <div className="grid grid-cols-2 border border-[#E2DFD7] rounded bg-[#EFECE4] divide-x divide-[#E2DFD7] text-xs">
              <div className="px-3 py-2 flex items-center justify-between">
                <span className="text-[#52605B]">Ridge Expected</span>
                <span className="font-mono-tabular font-semibold text-[#16201D]">
                  {prediction.expected_cases_ridge.toFixed(1)} cases
                </span>
              </div>
              <div className="px-3 py-2 flex items-center justify-between">
                <span className="text-[#52605B]">Tree Expected</span>
                <span className="font-mono-tabular font-semibold text-[#16201D]">
                  {prediction.expected_cases_tree.toFixed(1)} cases
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="text-xs text-[#52605B]">Loading environmental telemetry...</div>
        )}
      </section>

      {/* SECTION 02: White-Box Rule Audit & What-If Climate Stress Test */}
      <section className="p-4 border-b border-[#E2DFD7] space-y-3">
        <SectionHeader
          number="02"
          title="Rule Audit & Climate Stress Test"
          provenance="WHITE-BOX TREE & LINEAR ENGINE"
        />

        {prediction ? (
          <div className="space-y-3">
            {/* Decision Tree Rule Trace */}
            <div className="border border-[#E2DFD7] rounded bg-[#F6F5F0] p-3">
              <div className="text-[10px] font-semibold uppercase tracking-[0.06em] text-[#52605B] mb-2">
                Decision Tree Split Trace
              </div>
              <ol className="space-y-1.5 text-xs">
                {prediction.decision_rules.map((rule, idx) => {
                  const isLeaf = idx === prediction.decision_rules.length - 1;
                  return (
                    <li
                      key={idx}
                      className={`px-2.5 py-1.5 rounded border font-mono-tabular text-[11px] ${
                        isLeaf
                          ? "bg-[#E9F3F0] border-[#B7D8CF] text-[#0F5C4C] font-semibold"
                          : "bg-[#FFFFFF] border-[#E2DFD7] text-[#16201D]"
                      }`}
                    >
                      {isLeaf ? rule : `${idx + 1}. ${rule}`}
                    </li>
                  );
                })}
              </ol>
            </div>

            {/* Diverging Horizontal Bar Chart for Top Drivers */}
            <div className="border border-[#E2DFD7] rounded bg-[#FFFFFF] p-3">
              <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-[0.06em] text-[#52605B] mb-2">
                <span>Top Standardized Risk Drivers (z · coef)</span>
                <span className="font-mono-tabular font-normal">
                  <span className="text-[#B91C1C]">+Risk</span> /{" "}
                  <span className="text-[#0F5C4C]">−Protective</span>
                </span>
              </div>
              <div className="space-y-2">
                {prediction.top_drivers.map((d) => {
                  const isPos = d.contribution >= 0;
                  const widthPct = Math.min(100, (Math.abs(d.contribution) / maxAbsDriver) * 100);
                  return (
                    <div key={d.feature} className="text-xs">
                      <div className="flex items-center justify-between text-[11px] mb-0.5">
                        <span className="text-[#16201D] font-medium truncate pr-2">
                          {d.label}{" "}
                          <span className="font-mono-tabular text-[#52605B]">
                            ({d.value}
                            {d.unit ? ` ${d.unit}` : ""})
                          </span>
                        </span>
                        <span
                          className={`font-mono-tabular font-semibold shrink-0 ${
                            isPos ? "text-[#B91C1C]" : "text-[#0F5C4C]"
                          }`}
                        >
                          {isPos ? "+" : ""}
                          {d.contribution.toFixed(3)}
                        </span>
                      </div>
                      <div className="w-full h-2 rounded bg-[#EFECE4] overflow-hidden">
                        <div
                          className="h-full rounded transition-all duration-150"
                          style={{
                            width: `${widthPct}%`,
                            backgroundColor: isPos ? "#B91C1C" : "#0F5C4C",
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* What-If Climate Stress Test Controls */}
            <div className="border border-[#E2DFD7] rounded bg-[#F6F5F0] p-3 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-[#16201D]">
                  <Sliders className="w-3.5 h-3.5 text-[#0F5C4C]" />
                  What-If Climate Stress Test
                </span>
                {prediction.what_if_applied && (
                  <span className="font-mono-tabular text-[10px] px-1.5 py-0.5 rounded bg-[#FEF8EC] border border-[#FDE68A] text-[#B45309]">
                    SIMULATED
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div>
                  <div className="flex justify-between text-[11px] mb-1">
                    <span className="text-[#52605B]">Rainfall</span>
                    <span className="font-mono-tabular font-semibold text-[#16201D]">
                      {whatIfDeltas.rainfall_delta_pct > 0 ? "+" : ""}
                      {whatIfDeltas.rainfall_delta_pct}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min="-50"
                    max="100"
                    step="5"
                    value={whatIfDeltas.rainfall_delta_pct}
                    onChange={(e) =>
                      onChangeWhatIf({ ...whatIfDeltas, rainfall_delta_pct: Number(e.target.value) })
                    }
                    className="w-full accent-[#0F5C4C]"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-[11px] mb-1">
                    <span className="text-[#52605B]">Temp</span>
                    <span className="font-mono-tabular font-semibold text-[#16201D]">
                      {whatIfDeltas.temp_delta_c > 0 ? "+" : ""}
                      {whatIfDeltas.temp_delta_c.toFixed(1)}°C
                    </span>
                  </div>
                  <input
                    type="range"
                    min="-2.0"
                    max="3.0"
                    step="0.5"
                    value={whatIfDeltas.temp_delta_c}
                    onChange={(e) =>
                      onChangeWhatIf({ ...whatIfDeltas, temp_delta_c: Number(e.target.value) })
                    }
                    className="w-full accent-[#0F5C4C]"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-[11px] mb-1">
                    <span className="text-[#52605B]">Humidity</span>
                    <span className="font-mono-tabular font-semibold text-[#16201D]">
                      {whatIfDeltas.humidity_delta_pct > 0 ? "+" : ""}
                      {whatIfDeltas.humidity_delta_pct}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min="-20"
                    max="20"
                    step="2"
                    value={whatIfDeltas.humidity_delta_pct}
                    onChange={(e) =>
                      onChangeWhatIf({ ...whatIfDeltas, humidity_delta_pct: Number(e.target.value) })
                    }
                    className="w-full accent-[#0F5C4C]"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={onResetWhatIf}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium bg-[#FFFFFF] border border-[#E2DFD7] text-[#16201D] hover:border-[#C9C4B8] transition-colors duration-150"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  Reset to Live Telemetry
                </button>
                <button
                  type="button"
                  onClick={onRunWhatIf}
                  disabled={loadingPrediction}
                  className="px-3 py-1.5 rounded text-xs font-semibold bg-[#0F5C4C] text-white hover:bg-[#0B463A] disabled:opacity-60 transition-colors duration-150"
                >
                  Run Stress Test
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div className="text-xs text-[#52605B]">Awaiting prediction...</div>
        )}
      </section>

      {/* SECTION 03: LGU 4S Resource Dispatch Optimizer */}
      <section className="p-4 border-b border-[#E2DFD7] space-y-3">
        <SectionHeader
          number="03"
          title="LGU 4S Resource Dispatch Optimizer"
          provenance="RISK × DENSITY ALLOCATION"
        />

        {isWeatherOnly ? (
          <div className="rounded border border-[#FDE68A] bg-[#FEF8EC] p-3 text-xs text-[#52605B] space-y-2">
            <p>
              Barangay-level 4S team allocation requires Project CCHAIN spatial coverage (WorldPop +
              Google Open Buildings footprints).
            </p>
            {nearestCityObj && (
              <button
                type="button"
                onClick={() => onJumpToNearestCity(nearestCityObj.adm3_pcode)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold bg-[#0F5C4C] text-white hover:bg-[#0B463A] transition-colors duration-150"
              >
                <Navigation className="w-3.5 h-3.5" />
                Jump to {nearestCityObj.adm3_en}
              </button>
            )}
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <label htmlFor="teams-input" className="text-[#52605B] font-medium">
                  Available Response Teams:
                </label>
                <input
                  id="teams-input"
                  type="number"
                  min={1}
                  max={200}
                  value={teamsCount}
                  onChange={(e) =>
                    onChangeTeamsCount(Math.max(1, Math.min(200, Number(e.target.value) || 1)))
                  }
                  className="w-16 rounded border border-[#E2DFD7] bg-[#FFFFFF] px-2 py-1 text-xs font-mono-tabular text-center text-[#16201D] focus:outline-none focus:border-[#0F5C4C]"
                />
                <button
                  type="button"
                  onClick={onRunDispatch}
                  disabled={loadingDispatch}
                  className="px-2.5 py-1 rounded text-xs font-semibold bg-[#0F5C4C] text-white hover:bg-[#0B463A] disabled:opacity-60 transition-colors duration-150"
                >
                  {loadingDispatch ? "Ranking..." : "Rank"}
                </button>
              </div>
              <button
                type="button"
                onClick={onExportDispatchCsv}
                disabled={!dispatchData?.dispatches?.length}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium bg-[#FFFFFF] border border-[#E2DFD7] text-[#16201D] hover:border-[#C9C4B8] disabled:opacity-50 transition-colors duration-150"
              >
                <Download className="w-3.5 h-3.5" />
                Export Dispatch CSV
              </button>
            </div>

            <div className="overflow-x-auto border border-[#E2DFD7] rounded">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#EFECE4] text-[#52605B] text-[10px] uppercase tracking-[0.05em] border-b border-[#E2DFD7]">
                  <tr>
                    <th className="px-2.5 py-2">Rank</th>
                    <th className="px-2.5 py-2">Barangay</th>
                    <th className="px-2.5 py-2">Tier</th>
                    <th className="px-2.5 py-2 text-right">Prob</th>
                    <th className="px-2.5 py-2 text-right">Surge</th>
                    <th className="px-2.5 py-2 text-right">Density</th>
                    <th className="px-2.5 py-2 text-right">Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E2DFD7] bg-[#FFFFFF]">
                  {dispatchData?.dispatches?.length ? (
                    dispatchData.dispatches.map((d) => (
                      <tr
                        key={d.adm4_pcode}
                        onClick={() => onSelectBarangay(d.adm4_pcode)}
                        className="hover:bg-[#F6F5F0] cursor-pointer transition-colors duration-150"
                      >
                        <td className="px-2.5 py-1.5 font-mono-tabular font-semibold text-[#16201D]">
                          #{d.rank}
                        </td>
                        <td className="px-2.5 py-1.5 font-medium text-[#16201D]">{d.adm4_en}</td>
                        <td className="px-2.5 py-1.5">
                          <span
                            className={`inline-block px-1.5 py-0.5 rounded border text-[10px] font-semibold ${
                              TIER_BADGE[d.risk_tier] || ""
                            }`}
                          >
                            {d.risk_tier === "Active Outbreak / Dispatch 4S"
                              ? "Active 4S"
                              : d.risk_tier}
                          </span>
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono-tabular">
                          {d.outbreak_probability_pct.toFixed(1)}%
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono-tabular">
                          {d.surge_ratio.toFixed(2)}x
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono-tabular">
                          {Math.round(d.pop_density).toLocaleString()}
                        </td>
                        <td className="px-2.5 py-1.5 text-right font-mono-tabular font-semibold text-[#0F5C4C]">
                          {d.priority_score.toFixed(1)}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={7} className="px-3 py-4 text-center text-[#52605B]">
                        Loading dispatch priorities...
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>

      {/* SECTION 04: Resident & BHERT Action Bulletin */}
      <section className="p-4 space-y-3">
        <SectionHeader
          number="04"
          title="Resident & BHERT Action Bulletin"
          provenance="DOH 4S PROTOCOL ENGINE"
        />

        {adv ? (
          <div className={`rounded border p-3.5 space-y-2.5 ${tierBadgeClass}`}>
            <div className="flex items-center gap-2.5">
              <span
                className={`w-3 h-3 rounded-full shrink-0 ${
                  TRAFFIC_DOT[adv.traffic_light] || "bg-[#52605B]"
                }`}
              />
              <h4 className="font-display text-sm font-bold text-[#16201D]">{adv.headline}</h4>
            </div>
            <p className="text-xs text-[#16201D] leading-relaxed">{adv.weather_narrative}</p>
            <ul className="space-y-1.5 pt-1">
              {adv.doh_4s_checklist.map((item, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2 rounded border border-[#E2DFD7] bg-[#FFFFFF] px-2.5 py-1.5 text-xs text-[#16201D]"
                >
                  <Check className="w-3.5 h-3.5 text-[#0F5C4C] shrink-0 mt-0.5" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="text-xs text-[#52605B]">Awaiting advisory...</div>
        )}
      </section>
    </aside>
  );
}
