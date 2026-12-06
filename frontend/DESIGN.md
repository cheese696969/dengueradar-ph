# DengueRadar PH — Design System & Workstation Specification

> **Archetype:** Swiss-Cartographic Public Health Surveillance Workstation & Epidemiological Field Dossier  
> **Primary Users:** Philippine LGU City Health Officers (CHOs), Barangay Health Emergency Response Teams (BHERTs), and local residents  
> **Reference Aesthetic:** Archival topographic plates paired with clinical field-report clarity—zero dark-mode AI clichés, zero glassmorphism, zero purple-to-blue gradients.

---

## 1. Typography System

All three typefaces are loaded via Google Fonts in `frontend/index.html`. Default system fallbacks (`Inter`, `Roboto`, `Arial`, `Space Grotesk`) are explicitly prohibited.

| Role | Font Family | Weights | Usage |
| --- | --- | --- | --- |
| **Display & Headings** | `Bricolage Grotesque` | `600`, `700` | Application masthead, location titles, dossier section headers, primary KPI numerals |
| **Operational Copy & Controls** | `IBM Plex Sans` | `400`, `500`, `600` | Labels, dropdowns, search inputs, DOH **4S** advisories, narrative summaries |
| **Cartographic & Model Data** | `JetBrains Mono` | `400`, `500`, `600` | PSGC codes (`PH137503000`), WGS84 coordinates, distances (`km`), split thresholds, tabular telemetry (`font-variant-numeric: tabular-nums`) |

### Type Scale (8px Rhythm)
- **Masthead Title:** `18px` / `1.2` (`Bricolage Grotesque`, `700`, `-0.02em`)
- **Location Dossier Title:** `24px` / `1.15` (`Bricolage Grotesque`, `700`, `-0.02em`)
- **Section Heading (`H2`):** `14px` / `1.3` (`Bricolage Grotesque`, `600`, uppercase tracking `0.04em`)
- **Body & Controls:** `14px` / `1.5` (`IBM Plex Sans`, `400`/`500`)
- **Micro Metadata / Table Headers:** `11px` / `1.35` (`IBM Plex Sans`, `600`, uppercase tracking `0.06em`)
- **Monospace Telemetry:** `12px`–`13px` / `1.4` (`JetBrains Mono`, `500`, `tabular-nums`)

---

## 2. Color & Surface Tokens

### Archival Paper & Ink Palette
| Token | Hex | Role |
| --- | --- | --- |
| `--bg-vellum` | `#F6F5F0` | Primary application canvas (warm topographic vellum) |
| `--surface-paper` | `#FFFFFF` | Primary cards, dossier panels, map frame, inputs |
| `--surface-recessed` | `#EFECE4` | Tabular telemetry strips, table headers, placeholder frames |
| `--border-hairline` | `#E2DFD7` | Mandatory `1px solid` structural dividers and container borders |
| `--border-strong` | `#C9C4B8` | Active input borders and hover outlines |
| `--ink-primary` | `#16201D` | Headings, primary data values, active copy |
| `--ink-secondary` | `#52605B` | Field labels, subheadings, axis captions, secondary metadata |
| `--accent-canopy` | `#0F5C4C` | Philippine clinical canopy teal — primary buttons, active focus rings, calibrated markers |
| `--accent-canopy-soft` | `#E9F3F0` | Calibrated banner background tint |

### Four-State Epidemiological Risk Tiers (Cartographic Ink)
| Risk Tier | Hex | Soft Tint | Border | Meaning |
| --- | --- | --- | --- | --- |
| **Normal** | `#15803D` | `#ECFDF3` | `#BBF7D0` | Routine household monitoring; baseline transmission |
| **Breeding Watch** | `#B45309` | `#FEF8EC` | `#FDE68A` | Elevated rainfall/humidity favoring *Aedes aegypti* breeding |
| **Pre-Outbreak Alert** | `#C2410C` | `#FFF3EB` | `#FDBA74` | Pre-outbreak weather & lag alignment; intensify BHERT clean-up |
| **Active Outbreak / Dispatch 4S** | `#B91C1C` | `#FEF2F2` | `#FECACA` | High outbreak probability / surge threshold; deploy 4S misting & larviciding |

---

## 3. Hairline Surface Rules & Corner-Radius Constraints

- **Elevation Policy:** No heavy blurred drop shadows (`shadow-lg`, `shadow-xl`, `shadow-2xl` are forbidden). Depth is established strictly through tonal contrast (`#F6F5F0` vs. `#FFFFFF` vs. `#EFECE4`) and crisp `1px solid #E2DFD7` borders. Subtle `0 1px 2px rgba(22, 32, 29, 0.04)` is permitted only for floating autocomplete popovers and Leaflet map popups.
- **Corner Radii:** Architectural **`4px` (`rounded`)** for buttons, inputs, badges, and table cells; **`8px` (`rounded-lg`)** for outer workstation panels and the map frame. Rounded pill blobs (`rounded-full`) are limited to tiny `8px` status dots and map circle markers.
- **Spacing Scale:** Strictly anchored to an **8px grid** (`4px`, `8px`, `12px`, `16px`, `24px`, `32px`).

---

## 4. Asymmetric Two-Zone Operational Workbench

Instead of a uniform bento grid, the viewport splits into two asymmetric functional zones below a `56px` full-bleed operational header:

1. **Top Operational Header (`56px` height, `#FFFFFF`, `1px solid #E2DFD7` bottom hairline):**
   - Left: Wordmark (`DengueRadar PH`) + domain subtitle (`Philippine LGU Dengue Surveillance & 4S Dispatch`).
   - Right: Live API & artifact status badge + Manila anchor date (`YYYY-MM-DD`, `JetBrains Mono`) + monsoon phase context (*Habagat* / *Amihan*).
2. **Left Cartographic Canvas (~58% / `lg:col-span-7` on desktop):**
   - Integrated **Location & Pin-Drop Toolbar** (Philippine Open-Meteo place autocomplete + 12 calibrated CCHAIN city selector + barangay zoom selector).
   - **Calibration & Proximity Snap Banner** anchored directly to the top edge of the map canvas.
   - **Interactive Leaflet Topographic Map** (`CartoDB Positron` light archival basemap) supporting arbitrary click-to-drop-pin (`POST /api/v1/predict-coords`) and direct clicks on color-coded barangay markers (`GET /api/v1/cities/{adm3_pcode}/barangay-deck`).
   - Full-bleed **Risk Tier Legend & Barangay Distribution Strip** beneath the map.
3. **Right Epidemiological Dossier Rail (~42% / `lg:col-span-5` on desktop):**
   - Structured vertical dossier separated by `1px solid #E2DFD7` full-bleed hairline rules:
     1. **Dossier Header & Calibration Status Strip** (mirrors active location, PSGC code, coordinates, and calibration state).
     2. **Prediction Readout Frame** (Outbreak probability, Decision Tree alert, Ridge/Tree expected cases, Surge Ratio).
     3. **White-Box Explainability & What-If Climate Stress Test Frame** (Decision Tree rules + linear driver bars + rainfall/temp/humidity sliders).
     4. **LGU 4S Dispatch Optimizer & Resident Advisory Frame** (Team allocation ranking + DOH **4S** checklist).

---

## 5. Calibration Status & Proximity Snap Badge Specifications

Every location selection or map pin-drop resolves into one of two unmistakable calibration banners:

### A. Calibrated Model (`is_weather_only_estimate === false`)
- **Surface:** `#E9F3F0` background, `1px solid #0F5C4C` left accent rule (`4px` solid bar) + `1px solid #B7D8CF` border.
- **Badge Label:** `CALIBRATED BARANGAY MODEL` (Tier 2 `adm4`) or `CALIBRATED CITY MODEL` (Tier 1 `adm3`).
- **Details:** Displays PSGC code (`JetBrains Mono`), confirmation of local WorldPop population density & Google Open Buildings footprint calibration, and when triggered by a map pin drop or geocode search within `3.0 km`:
  > `Snapped {snapped_distance_km} km to nearest calibrated barangay: {resolved_name}`

### B. Weather-Only Estimate (`is_weather_only_estimate === true`)
- **Surface:** `#FEF8EC` background, `1px solid #B45309` left accent rule (`4px` solid bar) + `1px solid #FDE68A` border.
- **Badge Label:** `WEATHER-ONLY ESTIMATE (NO LOCAL HISTORICAL BASELINE)`
- **Details:** Displays exact coordinates (`JetBrains Mono`), notes that the location lies `{snapped_distance_km} km` beyond the `3.0 km` snap radius of the nearest calibrated CCHAIN barangay, and states that median CCHAIN spatial defaults are paired with live Open-Meteo weather telemetry.

---

## 6. Motion & Component Conventions

- **Transitions:** `150ms cubic-bezier(0.2, 0, 0, 1)` for hover borders, dropdown focus states, and tab switches.
- **Map Motion:** Crisp `map.flyTo([lat, lon], zoom, { duration: 0.6 })` when selecting a city, barangay, or geocoded search result.
- **No Unprompted Animation:** Zero staggered entrance fade-ins or pulsing hero badges; loading states use restrained inline text + subtle border indicators.
- **File Conventions:**
  - `src/api/client.js` — Typed fetch wrapper for `/api/v1/*` endpoints.
  - `src/components/MapExplorer.jsx` — Autocomplete search, CCHAIN city/barangay selectors, Leaflet pin-drop + barangay layer, and Calibration & Proximity Snap Banner.
  - `src/components/DossierPlaceholders.jsx` — Clean structured hairline frames for Prediction Readout, What-If Simulator, Dispatch Optimizer, and 4S Advisory (pending Step 2 sign-off).
