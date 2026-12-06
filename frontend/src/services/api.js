const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  return response.json();
}

export const api = {
  health: () => request("/health"),
  listInfrastructure: (params = {}) => {
    const clean = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined)
    );
    const query = new URLSearchParams(clean).toString();
    return request(`${API_BASE}/infrastructure/${query ? `?${query}` : ""}`);
  },
  triggerDiscovery: (payload = {}) =>
    request(`${API_BASE}/infrastructure/discover`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listFindings: (params = {}) => {
    const query = new URLSearchParams(params).toString();
    return request(`${API_BASE}/findings/${query ? `?${query}` : ""}`);
  },
  triggerScan: () =>
    request(`${API_BASE}/findings/scan`, {
      method: "POST",
    }),
  getGraph: () => request(`${API_BASE}/graph/`),
  getAttackPaths: () => request(`${API_BASE}/graph/attack-paths`),
  listAgents: () => request(`${API_BASE}/agents/`),
  listLogs: () => request(`${API_BASE}/logs/`),
};
