import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, CloudRain } from "lucide-react";
import {
  getBarangayDeck,
  getDiagnostics,
  getHealth,
  getLocations,
  optimizeDispatch,
  predictByCoords,
  predictByPcode,
} from "./api/client";
import { EpidemiologicalDossier } from "./components/EpidemiologicalDossier";
import { MapExplorer } from "./components/MapExplorer";
import { MethodologyAndValidation } from "./components/MethodologyAndValidation";

const DEFAULT_DELTAS = {
  rainfall_delta_pct: 0,
  temp_delta_c: 0,
  humidity_delta_pct: 0,
};

function getMonsoonContext(anchorDateStr) {
  if (!anchorDateStr) return "Monsoon: --";
  const month = parseInt(anchorDateStr.split("-")[1], 10);
  if ([6, 7, 8, 9, 10].includes(month)) return "Habagat (Southwest Monsoon)";
  if ([11, 12, 1, 2].includes(month)) return "Amihan (Northeast Monsoon)";
  return "Dry / Inter-Monsoon Transition";
}

function haversineApproxKm(lat1, lon1, lat2, lon2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371.0088 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [diagnostics, setDiagnostics] = useState(null);
  const [cities, setCities] = useState([]);
  const [barangays, setBarangays] = useState([]);
  const [selectedCity, setSelectedCity] = useState("");
  const [selectedBarangay, setSelectedBarangay] = useState("");
  const [barangayDeck, setBarangayDeck] = useState(null);
  const [prediction, setPrediction] = useState(null);

  const [lastPinCoords, setLastPinCoords] = useState(null);
  const [whatIfDeltas, setWhatIfDeltas] = useState(DEFAULT_DELTAS);

  const [teamsCount, setTeamsCount] = useState(5);
  const [dispatchData, setDispatchData] = useState(null);
  const [loadingDispatch, setLoadingDispatch] = useState(false);

  const [loadingMap, setLoadingMap] = useState(false);
  const [loadingPrediction, setLoadingPrediction] = useState(false);
  const [error, setError] = useState("");

  const runDispatch = useCallback(async (adm3Pcode, teams = 5) => {
    if (!adm3Pcode) return;
    setLoadingDispatch(true);
    try {
      const res = await optimizeDispatch(adm3Pcode, teams);
      setDispatchData(res);
    } catch (err) {
      setError(err.message || "Failed to optimize 4S dispatch.");
    } finally {
      setLoadingDispatch(false);
    }
  }, []);

  const loadCityBundle = useCallback(
    async (adm3Pcode, autoPredict = true, teams = 5) => {
      setError("");
      setSelectedCity(adm3Pcode);
      setSelectedBarangay("");
      setLastPinCoords(null);
      setWhatIfDeltas(DEFAULT_DELTAS);
      setLoadingMap(true);
      if (autoPredict) setLoadingPrediction(true);

      try {
        const [locRes, deckRes, predRes, dispRes] = await Promise.all([
          getLocations(adm3Pcode),
          getBarangayDeck(adm3Pcode),
          autoPredict ? predictByPcode({ pcode: adm3Pcode }) : Promise.resolve(null),
          optimizeDispatch(adm3Pcode, teams),
        ]);
        setBarangays(locRes.barangays || []);
        setBarangayDeck(deckRes);
        setDispatchData(dispRes);
        if (predRes) setPrediction(predRes);
      } catch (err) {
        setError(err.message || "Failed to load city surveillance data.");
      } finally {
        setLoadingMap(false);
        if (autoPredict) setLoadingPrediction(false);
      }
    },
    []
  );

  useEffect(() => {
    async function init() {
      try {
        const [healthRes, locRes, diagRes] = await Promise.all([
          getHealth(),
          getLocations(),
          getDiagnostics(),
        ]);
        setHealth(healthRes);
        setDiagnostics(diagRes);
        const cityList = locRes.cities || [];
        setCities(cityList);
        if (cityList.length > 0) {
          const defaultCity =
            cityList.find((c) => c.adm3_pcode === "PH137503000") || cityList[0];
          await loadCityBundle(defaultCity.adm3_pcode, true, 5);
        }
      } catch (err) {
        setError(err.message || "Unable to connect to DengueRadar PH API.");
      }
    }
    init();
  }, [loadCityBundle]);

  const handleSelectCity = (adm3Pcode) => {
    if (!adm3Pcode) return;
    loadCityBundle(adm3Pcode, true, teamsCount);
  };

  const handleSelectBarangay = async (adm4Pcode) => {
    setError("");
    setSelectedBarangay(adm4Pcode);
    setLastPinCoords(null);
    setWhatIfDeltas(DEFAULT_DELTAS);
    const targetPcode = adm4Pcode || selectedCity;
    if (!targetPcode) return;

    setLoadingPrediction(true);
    try {
      const pred = await predictByPcode({ pcode: targetPcode });
      setPrediction(pred);
    } catch (err) {
      setError(err.message || "Prediction request failed.");
    } finally {
      setLoadingPrediction(false);
    }
  };

  const handlePinDrop = async ({ lat, lon, label }) => {
    setError("");
    setWhatIfDeltas(DEFAULT_DELTAS);
    setLoadingPrediction(true);
    try {
      const pred = await predictByCoords({ lat, lon, label });
      setPrediction(pred);

      if (!pred.is_weather_only_estimate && pred.adm3_pcode) {
        setLastPinCoords(null);
        if (pred.adm3_pcode !== selectedCity) {
          await loadCityBundle(pred.adm3_pcode, false, teamsCount);
        }
        if (pred.adm4_pcode) {
          setSelectedBarangay(pred.adm4_pcode);
        }
      } else {
        setSelectedBarangay("");
        setLastPinCoords({ lat, lon, label });
      }
    } catch (err) {
      setError(err.message || "Coordinate prediction failed.");
    } finally {
      setLoadingPrediction(false);
    }
  };

  const handleRunWhatIf = async () => {
    if (!prediction) return;
    setError("");
    setLoadingPrediction(true);
    try {
      let pred;
      if (prediction.is_weather_only_estimate && lastPinCoords) {
        pred = await predictByCoords({
          lat: lastPinCoords.lat,
          lon: lastPinCoords.lon,
          label: lastPinCoords.label,
          ...whatIfDeltas,
        });
      } else {
        const targetPcode = prediction.pcode || selectedBarangay || selectedCity;
        pred = await predictByPcode({
          pcode: targetPcode,
          ...whatIfDeltas,
        });
      }
      setPrediction(pred);
    } catch (err) {
      setError(err.message || "Stress test simulation failed.");
    } finally {
      setLoadingPrediction(false);
    }
  };

  const handleResetWhatIf = async () => {
    setWhatIfDeltas(DEFAULT_DELTAS);
    if (!prediction) return;
    setError("");
    setLoadingPrediction(true);
    try {
      let pred;
      if (prediction.is_weather_only_estimate && lastPinCoords) {
        pred = await predictByCoords({
          lat: lastPinCoords.lat,
          lon: lastPinCoords.lon,
          label: lastPinCoords.label,
          ...DEFAULT_DELTAS,
        });
      } else {
        const targetPcode = prediction.pcode || selectedBarangay || selectedCity;
        pred = await predictByPcode({
          pcode: targetPcode,
          ...DEFAULT_DELTAS,
        });
      }
      setPrediction(pred);
    } catch (err) {
      setError(err.message || "Failed to reset live telemetry.");
    } finally {
      setLoadingPrediction(false);
    }
  };

  const handleExportDispatchCsv = () => {
    if (!dispatchData?.dispatches?.length) return;
    const headers = [
      "rank",
      "adm3_pcode",
      "adm3_en",
      "adm4_pcode",
      "adm4_en",
      "risk_tier",
      "priority_score",
      "outbreak_probability_pct",
      "surge_ratio",
      "pop_count_total",
      "pop_density",
      "google_bldgs_density",
      "recommended_action",
    ];
    const rows = [headers.join(",")];
    for (const d of dispatchData.dispatches) {
      const vals = [
        d.rank,
        dispatchData.adm3_pcode,
        dispatchData.adm3_en,
        d.adm4_pcode,
        d.adm4_en,
        d.risk_tier,
        d.priority_score,
        d.outbreak_probability_pct,
        d.surge_ratio,
        d.pop_count_total,
        d.pop_density,
        d.google_bldgs_density,
        d.recommended_action,
      ].map((v) => `"${String(v).replace(/"/g, '""')}"`);
      rows.push(vals.join(","));
    }
    const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `dengueradar_dispatch_${dispatchData.adm3_pcode}_${dispatchData.anchor_date}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const selectedCityObj = useMemo(
    () => cities.find((c) => c.adm3_pcode === selectedCity) || null,
    [cities, selectedCity]
  );

  const selectedBarangayObj = useMemo(
    () => barangays.find((b) => b.adm4_pcode === selectedBarangay) || null,
    [barangays, selectedBarangay]
  );

  const nearestCityObj = useMemo(() => {
    if (!prediction?.is_weather_only_estimate || cities.length === 0) return null;
    let best = cities[0];
    let bestDist = Infinity;
    for (const c of cities) {
      const d = haversineApproxKm(
        prediction.resolved_lat,
        prediction.resolved_lon,
        c.centroid_lat,
        c.centroid_lon
      );
      if (d < bestDist) {
        bestDist = d;
        best = c;
      }
    }
    return best;
  }, [prediction, cities]);

  const anchorDate = prediction?.weather_summary?.anchor_date || barangayDeck?.anchor_date || "";

  return (
    <div className="min-h-screen bg-[#F6F5F0] text-[#16201D] flex flex-col">
      {/* Operational Header Bar */}
      <header className="bg-[#FFFFFF] border-b border-[#E2DFD7] sticky top-0 z-30">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-8 h-8 rounded bg-[#0F5C4C] text-white flex items-center justify-center font-display font-bold text-sm shrink-0">
              DR
            </div>
            <div className="truncate">
              <h1 className="font-display text-base sm:text-lg font-bold tracking-tight text-[#16201D] leading-tight">
                DengueRadar PH
              </h1>
              <p className="text-[11px] text-[#52605B] truncate">
                Philippine LGU Dengue Surveillance Workstation &amp; 4S Field Dossier
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 text-xs shrink-0">
            <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-[#E2DFD7] bg-[#EFECE4] text-[#52605B]">
              <CloudRain className="w-3.5 h-3.5 text-[#0F5C4C]" />
              {getMonsoonContext(anchorDate)}
            </span>
            {anchorDate && (
              <span className="hidden sm:inline-flex font-mono-tabular px-2.5 py-1 rounded border border-[#E2DFD7] bg-[#FFFFFF] text-[#16201D]">
                {anchorDate}
              </span>
            )}
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-[#B7D8CF] bg-[#E9F3F0] text-[#0F5C4C] font-medium">
              <Activity className="w-3.5 h-3.5" />
              {health
                ? `${health.cities_count} Cities · ${health.barangays_count} Brgys`
                : "Connecting"}
            </span>
          </div>
        </div>
      </header>

      {/* Main Asymmetric Two-Zone Workbench */}
      <main className="max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 flex-1 space-y-6">
        {error && (
          <div className="rounded border border-[#FECACA] bg-[#FEF2F2] px-4 py-2.5 text-xs text-[#B91C1C] flex items-center justify-between">
            <span>{error}</span>
            <button
              type="button"
              onClick={() => setError("")}
              className="underline font-medium ml-4"
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Dominant Left Cartographic Canvas (~58%) */}
          <div className="lg:col-span-7 lg:sticky lg:top-20">
            <MapExplorer
              cities={cities}
              barangays={barangays}
              selectedCity={selectedCity}
              selectedBarangay={selectedBarangay}
              barangayDeck={barangayDeck}
              prediction={prediction}
              loadingMap={loadingMap}
              loadingPrediction={loadingPrediction}
              onSelectCity={handleSelectCity}
              onSelectBarangay={handleSelectBarangay}
              onPinDrop={handlePinDrop}
            />
          </div>

          {/* Structured Right Epidemiological Dossier Rail (~42%) */}
          <div className="lg:col-span-5">
            <EpidemiologicalDossier
              prediction={prediction}
              loadingPrediction={loadingPrediction}
              selectedCityObj={selectedCityObj}
              selectedBarangayObj={selectedBarangayObj}
              whatIfDeltas={whatIfDeltas}
              onChangeWhatIf={setWhatIfDeltas}
              onRunWhatIf={handleRunWhatIf}
              onResetWhatIf={handleResetWhatIf}
              teamsCount={teamsCount}
              onChangeTeamsCount={setTeamsCount}
              dispatchData={dispatchData}
              loadingDispatch={loadingDispatch}
              onRunDispatch={() => runDispatch(selectedCity, teamsCount)}
              onExportDispatchCsv={handleExportDispatchCsv}
              onSelectBarangay={handleSelectBarangay}
              nearestCityObj={nearestCityObj}
              onJumpToNearestCity={handleSelectCity}
            />
          </div>
        </div>

        {/* Below-the-Fold System Explanation & Holdout Validation Benchmarks */}
        <MethodologyAndValidation diagnostics={diagnostics} />
      </main>
    </div>
  );
}
