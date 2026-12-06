import { useCallback, useEffect, useState } from "react";
import { Activity, CloudRain } from "lucide-react";
import {
  getBarangayDeck,
  getHealth,
  getLocations,
  predictByCoords,
  predictByPcode,
} from "./api/client";
import { DossierPlaceholders } from "./components/DossierPlaceholders";
import { MapExplorer } from "./components/MapExplorer";

function getMonsoonContext(anchorDateStr) {
  if (!anchorDateStr) return "Monsoon: --";
  const month = parseInt(anchorDateStr.split("-")[1], 10);
  if ([6, 7, 8, 9, 10].includes(month)) return "Habagat (Southwest Monsoon)";
  if ([11, 12, 1, 2].includes(month)) return "Amihan (Northeast Monsoon)";
  return "Dry / Inter-Monsoon Transition";
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [cities, setCities] = useState([]);
  const [barangays, setBarangays] = useState([]);
  const [selectedCity, setSelectedCity] = useState("");
  const [selectedBarangay, setSelectedBarangay] = useState("");
  const [barangayDeck, setBarangayDeck] = useState(null);
  const [prediction, setPrediction] = useState(null);
  const [loadingMap, setLoadingMap] = useState(false);
  const [loadingPrediction, setLoadingPrediction] = useState(false);
  const [error, setError] = useState("");

  const loadCityBundle = useCallback(async (adm3Pcode, autoPredict = true) => {
    setError("");
    setSelectedCity(adm3Pcode);
    setSelectedBarangay("");
    setLoadingMap(true);
    if (autoPredict) setLoadingPrediction(true);

    try {
      const [locRes, deckRes, predRes] = await Promise.all([
        getLocations(adm3Pcode),
        getBarangayDeck(adm3Pcode),
        autoPredict ? predictByPcode({ pcode: adm3Pcode }) : Promise.resolve(null),
      ]);
      setBarangays(locRes.barangays || []);
      setBarangayDeck(deckRes);
      if (predRes) setPrediction(predRes);
    } catch (err) {
      setError(err.message || "Failed to load city surveillance data.");
    } finally {
      setLoadingMap(false);
      if (autoPredict) setLoadingPrediction(false);
    }
  }, []);

  useEffect(() => {
    async function init() {
      try {
        const [healthRes, locRes] = await Promise.all([getHealth(), getLocations()]);
        setHealth(healthRes);
        const cityList = locRes.cities || [];
        setCities(cityList);
        if (cityList.length > 0) {
          const defaultCity =
            cityList.find((c) => c.adm3_pcode === "PH137503000") || cityList[0];
          await loadCityBundle(defaultCity.adm3_pcode, true);
        }
      } catch (err) {
        setError(err.message || "Unable to connect to DengueRadar PH API.");
      }
    }
    init();
  }, [loadCityBundle]);

  const handleSelectCity = (adm3Pcode) => {
    if (!adm3Pcode) return;
    loadCityBundle(adm3Pcode, true);
  };

  const handleSelectBarangay = async (adm4Pcode) => {
    setError("");
    setSelectedBarangay(adm4Pcode);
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
    setLoadingPrediction(true);
    try {
      const pred = await predictByCoords({ lat, lon, label });
      setPrediction(pred);

      if (!pred.is_weather_only_estimate && pred.adm3_pcode) {
        if (pred.adm3_pcode !== selectedCity) {
          await loadCityBundle(pred.adm3_pcode, false);
        }
        if (pred.adm4_pcode) {
          setSelectedBarangay(pred.adm4_pcode);
        }
      } else {
        setSelectedBarangay("");
      }
    } catch (err) {
      setError(err.message || "Coordinate prediction failed.");
    } finally {
      setLoadingPrediction(false);
    }
  };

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
      <main className="max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-6 flex-1 space-y-4">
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
          <div className="lg:col-span-7">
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
            <DossierPlaceholders
              prediction={prediction}
              loadingPrediction={loadingPrediction}
            />
          </div>
        </div>
      </main>
    </div>
  );
}
