// Every call to the backend goes through here.
async function request(path, options) {
  const response = await fetch(`/api${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "Please check your input.";
    throw new Error(detail);
  }
  return data;
}

export const getDashboard = () => request("/dashboard");
export const getExplanation = (facilityId, medicineId) =>
  request(`/explain/${facilityId}/${medicineId}`);
export const resetDemo = () => request("/demo/reset", { method: "POST" });

export function decide(action, proposal, decidedBy) {
  const { medicine_id, from_id, to_id, quantity } = proposal;
  return request(`/transfers/${action}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ medicine_id, from_id, to_id, quantity, decided_by: decidedBy }),
  });
}
