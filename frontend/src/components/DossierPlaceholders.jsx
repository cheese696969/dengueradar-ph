import { CalibrationBanner } from "./CalibrationBanner";

function PlaceholderSection({ number, title, description }) {
  return (
    <div className="p-4 border-b last:border-b-0 border-[#E2DFD7]">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h3 className="font-display text-xs font-semibold uppercase tracking-[0.06em] text-[#16201D]">
          {number} · {title}
        </h3>
        <span className="font-mono-tabular text-[10px] uppercase tracking-[0.06em] text-[#52605B] bg-[#EFECE4] border border-[#E2DFD7] rounded px-1.5 py-0.5">
          Step 2 Module
        </span>
      </div>
      <div className="rounded border border-dashed border-[#C9C4B8] bg-[#F6F5F0] px-3.5 py-4 text-xs text-[#52605B]">
        {description}
      </div>
    </div>
  );
}

export function DossierPlaceholders({ prediction, loadingPrediction }) {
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
            <span className="font-mono-tabular text-xs font-semibold px-2 py-1 rounded border border-[#E2DFD7] bg-[#EFECE4] text-[#16201D] shrink-0">
              {prediction.risk_tier}
            </span>
          )}
        </div>

        <CalibrationBanner prediction={prediction} loading={loadingPrediction} compact />

        {prediction && (
          <div className="grid grid-cols-3 border border-[#E2DFD7] rounded bg-[#F6F5F0] divide-x divide-[#E2DFD7] text-xs">
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">Prob</div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                {prediction.outbreak_probability_pct.toFixed(1)}%
              </div>
            </div>
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">Surge</div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                {prediction.surge_ratio.toFixed(2)}x
              </div>
            </div>
            <div className="px-3 py-2">
              <div className="text-[10px] uppercase tracking-[0.06em] text-[#52605B]">Anchor</div>
              <div className="font-mono-tabular font-semibold text-[#16201D] mt-0.5">
                {prediction.weather_summary.anchor_date}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Structured Placeholder Frames for Step 2 */}
      <PlaceholderSection
        number="01"
        title="Prediction Readout & Weather Telemetry"
        description="LogisticRegression outbreak probability, DecisionTreeClassifier alert, Ridge & Tree monthly case projections, and trailing 60-day / 14-day Open-Meteo rainfall, temperature, and humidity strips."
      />
      <PlaceholderSection
        number="02"
        title="White-Box Rule Path & What-If Climate Stress Test"
        description="Root-to-leaf Decision Tree split rules, top standardized linear risk drivers, and interactive Rainfall / Temperature / Humidity perturbation sliders."
      />
      <PlaceholderSection
        number="03"
        title="LGU 4S Resource Dispatch Optimizer"
        description="City-wide BHERT response team allocation table ranking barangays by outbreak probability, surge ratio, population density, and building density with CSV export."
      />
      <PlaceholderSection
        number="04"
        title="Resident Advisory Portal (DOH 4S)"
        description="Traffic-light risk guidance, plain-language weather outlook, and actionable DOH 4S household prevention checklist."
      />
    </aside>
  );
}
