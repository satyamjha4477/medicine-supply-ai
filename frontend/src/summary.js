// The four headline numbers. Kept outside the components so it can be tested.
export function summarise({ shortages, transfers, expiry }) {
  return [
    ["Critical shortages", shortages.filter((s) => s.status === "critical").length],
    ["Warnings", shortages.filter((s) => s.status === "warning").length],
    ["Pending transfers", transfers.length],
    ["Units likely to expire unused", expiry.reduce((sum, e) => sum + e.likely_wasted, 0)],
  ];
}
