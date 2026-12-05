import { expect, test } from "vitest";
import { summarise } from "./summary.js";

test("counts shortages, transfers and wasted units", () => {
  const result = summarise({
    shortages: [{ status: "critical" }, { status: "warning" }, { status: "warning" }],
    transfers: [{}],
    expiry: [{ likely_wasted: 10 }, { likely_wasted: 0 }],
  });
  expect(result.map(([, value]) => value)).toEqual([1, 2, 1, 10]);
});
