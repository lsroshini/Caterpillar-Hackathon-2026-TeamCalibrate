const API_BASE = import.meta.env.VITE_API_BASE || "";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `Request failed: ${response.status}`);
  }
  return response.json();
}

export const api = {
  getSummary: () => request("/api/dashboard/summary"),
  getActions: () => request("/api/dashboard/actions"),
  getEquipment: (params = {}) => {
    const query = new URLSearchParams(params).toString();
    return request(`/api/equipment?${query}`);
  },
};
