// Every call to the backend goes through here.
async function request(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  if (method !== "GET" && method !== "HEAD") {
    headers["X-Requested-With"] = "fetch";
  }

  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...options,
    headers,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    let detail = "Please check your input.";
    if (typeof data.detail === "string") {
      detail = data.detail;
    } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
      detail = data.detail[0].msg;
    }
    throw new Error(detail);
  }
  return data;
}

export const getAuthMe = () => request("/auth/me");
export const login = (username, password) =>
  request("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
export const logout = () => request("/auth/logout", { method: "POST" });

export const getDashboard = () => request("/dashboard");
export const getInventory = () => request("/inventory");
export const getExplanation = (facilityId, medicineId, signal) =>
  request(`/explain/${facilityId}/${medicineId}`, { signal });
export const resetDemo = () => request("/demo/reset", { method: "POST" });

export function decide(action, proposal, reason) {
  const { medicine_id, from_id, to_id, quantity } = proposal;
  const payload = { medicine_id, from_id, to_id, quantity };
  if (reason) payload.reason = reason;
  return request(`/transfers/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export const receiveTransfer = (transferId) =>
  request(`/transfers/${transferId}/receive`, { method: "POST" });

export function placePurchaseOrder(order) {
  const { facility_id, medicine_id, order_quantity: quantity } = order;
  return request("/procurement/order", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ facility_id, medicine_id, quantity }),
  });
}