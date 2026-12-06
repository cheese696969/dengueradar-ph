import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

const MODEL_LABELS = {
  naive_seasonal: "Naive Seasonal Baseline",
  decision_tree: "DecisionTreeClassifier",
  logistic_regression: "LogisticRegression",
  ridge: "Ridge Regressor",
  decision_tree_regressor: "DecisionTreeRegressor",
};

export function MethodologyAndValidation({ diagnostics }) {
  const [open, setOpen] = useState(false);

  return (
    <section className="bg-[#FFFFFF] border border-[#E2DFD7] rounded-lg overflow-hidden">
      {/* Header */}
      <div className="px-5 py-4 border-b border-[#E2DFD7] flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="font-display text-base font-bold text-[#16201D]">
            How DengueRadar PH Calculates Risk &amp; Validation Benchmarks
          </h2>
          <p className="text-xs text-[#52605B]">
            System architecture, 3.0 km spatial calibration rules, and 2020–2022 chronological holdout evaluation
          </p>
        </div>
        <span className="font-mono-tabular text-[10px] uppercase tracking-[0.06em] text-[#52605B] bg-[#EFECE4] border border-[#E2DFD7] rounded px-2 py-1">
          TRAIN &lt; 2020 · HOLDOUT 2020–2022
        </span>
      </div>

      {/* 3-Column Plain-Language System Overview */}
      <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-[#E2DFD7] border-b border-[#E2DFD7]">
        <div className="p-5 space-y-1.5">
          <div className="font-mono-tabular text-[11px] font-semibold uppercase tracking-[0.06em] text-[#0F5C4C]">
            01 · Lagged Meteorological Telemetry
          </div>
          <p className="text-xs text-[#52605B] leading-relaxed">
            Trailing 14-, 30-, and 60-day rainfall totals, rainy-day counts, optimal temperature days
            (25–32°C), and relative humidity windows capture{" "}
            <em className="text-[#16201D]">Aedes aegypti</em> breeding and viral incubation lag without
            relying on delayed clinic reporting.
          </p>
        </div>

        <div className="p-5 space-y-1.5">
          <div className="font-mono-tabular text-[11px] font-semibold uppercase tracking-[0.06em] text-[#0F5C4C]">
            02 · Two-Tier Spatial Calibration &amp; 3 km Snapping
          </div>
          <p className="text-xs text-[#52605B] leading-relaxed">
            Locations within <span className="font-mono-tabular font-semibold text-[#16201D]">3.0 km</span>{" "}
            of any of the 879 Project CCHAIN barangays snap automatically to WorldPop population density,
            Google Open Buildings footprints, and historical baselines. Outer municipalities fall back
            transparently to weather-only estimation.
          </p>
        </div>

        <div className="p-5 space-y-1.5">
          <div className="font-mono-tabular text-[11px] font-semibold uppercase tracking-[0.06em] text-[#0F5C4C]">
            03 · White-Box Dual-Model Scoring
          </div>
          <p className="text-xs text-[#52605B] leading-relaxed">
            Logistic Regression estimates outbreak probability (0–100%), Decision Trees emit auditable
            split thresholds for LGU oversight, and Ridge Regression projects monthly case volume relative
            to pre-2020 seasonal norms.
          </p>
        </div>
      </div>

      {/* Collapsible Holdout Benchmark Table */}
      <div className="bg-[#F6F5F0]">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          className="w-full px-5 py-3 flex items-center justify-between text-left hover:bg-[#EFECE4] transition-colors duration-150"
        >
          <span className="inline-flex items-center gap-2 text-xs font-semibold text-[#16201D]">
            {open ? (
              <ChevronDown className="w-4 h-4 text-[#0F5C4C]" />
            ) : (
              <ChevronRight className="w-4 h-4 text-[#0F5C4C]" />
            )}
            2020–2022 Chronological Holdout Benchmark Tables (Tier 1 &amp; Tier 2)
          </span>
          <span className="font-mono-tabular text-[11px] text-[#52605B]">
            {open ? "Hide Benchmarks" : "Inspect Benchmarks"}
          </span>
        </button>

        {open && (
          <div className="px-5 pb-5 pt-2 space-y-5 border-t border-[#E2DFD7]">
            {!diagnostics ? (
              <p className="text-xs text-[#52605B]">Loading validation diagnostics...</p>
            ) : (
              ["adm3", "adm4"].map((tierKey) => {
                const t = diagnostics.tiers?.[tierKey];
                if (!t) return null;
                const s = t.split_summary;
                return (
                  <div
                    key={tierKey}
                    className="bg-[#FFFFFF] border border-[#E2DFD7] rounded p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="font-display text-sm font-bold text-[#16201D]">
                        {tierKey === "adm3"
                          ? "Tier 1: City / Municipality Level (ADM3)"
                          : "Tier 2: Barangay Level (ADM4)"}
                      </h3>
                      <span className="font-mono-tabular text-[11px] text-[#52605B]">
                        Train ({s.train_date_min}..{s.train_date_max}): {s.train_rows.toLocaleString()} rows ·
                        Holdout ({s.test_date_min}..{s.test_date_max}): {s.test_rows.toLocaleString()} rows
                      </span>
                    </div>

                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {/* Classification Table */}
                      <div className="overflow-x-auto border border-[#E2DFD7] rounded">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-[#EFECE4] text-[#52605B] text-[10px] uppercase tracking-[0.05em] border-b border-[#E2DFD7]">
                            <tr>
                              <th className="px-3 py-2">Classifier</th>
                              <th className="px-3 py-2 text-right">PR-AUC</th>
                              <th className="px-3 py-2 text-right">ROC-AUC</th>
                              <th className="px-3 py-2 text-right">F1</th>
                              <th className="px-3 py-2 text-right">Precision</th>
                              <th className="px-3 py-2 text-right">Recall</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#E2DFD7]">
                            {Object.entries(t.classifier_benchmarks).map(([modelKey, m]) => (
                              <tr key={modelKey}>
                                <td className="px-3 py-2 font-medium text-[#16201D]">
                                  {MODEL_LABELS[modelKey] || modelKey}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.pr_auc.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.roc_auc.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.f1.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.precision.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.recall.toFixed(4)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      {/* Regression Table */}
                      <div className="overflow-x-auto border border-[#E2DFD7] rounded">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-[#EFECE4] text-[#52605B] text-[10px] uppercase tracking-[0.05em] border-b border-[#E2DFD7]">
                            <tr>
                              <th className="px-3 py-2">Regressor</th>
                              <th className="px-3 py-2 text-right">RMSE (log)</th>
                              <th className="px-3 py-2 text-right">MAE (log)</th>
                              <th className="px-3 py-2 text-right">R² (log)</th>
                              <th className="px-3 py-2 text-right">MAE (cases)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#E2DFD7]">
                            {Object.entries(t.regressor_benchmarks).map(([modelKey, m]) => (
                              <tr key={modelKey}>
                                <td className="px-3 py-2 font-medium text-[#16201D]">
                                  {MODEL_LABELS[modelKey] || modelKey}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.rmse_log.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.mae_log.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.r2_log.toFixed(4)}
                                </td>
                                <td className="px-3 py-2 text-right font-mono-tabular">
                                  {m.mae_cases.toFixed(2)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        )}
      </div>
    </section>
  );
}
