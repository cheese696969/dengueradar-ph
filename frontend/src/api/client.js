const API_BASE = "/api/v1";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // keep default error message
    }
    throw new Error(message);
  }

  return response.json();
}

export function getHealth() {
  return request("/health");
}

export function getLocations(adm3Pcode = null) {
  const qs = adm3Pcode ? `?adm3_pcode=${encodeURIComponent(adm3Pcode)}` : "";
  return request(`/locations${qs}`);
}

export function geocodePhilippines(query) {
  return request(`/geocode?q=${encodeURIComponent(query)}`);
}

export function predictByPcode(payload) {
  return request("/predict", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function predictByCoords(payload) {
  return request("/predict-coords", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getBarangayDeck(adm3Pcode) {
  return request(`/cities/${encodeURIComponent(adm3Pcode)}/barangay-deck`);
}


export function optimizeDispatch(adm3Pcode, availableTeams) {
  return request(`/cities/${encodeURIComponent(adm3Pcode)}/optimize-dispatch`, {
    method: "POST",
    body: JSON.stringify({
      adm3_pcode: adm3Pcode,
      available_teams: availableTeams,
    }),
  });
}

export function getDiagnostics() {
  return request("/diagnostics");
}
