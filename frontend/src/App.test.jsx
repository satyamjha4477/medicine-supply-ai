// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App.jsx";

const proposal = {
  medicine_id: 1, from_id: 2, to_id: 1, medicine: "Medicine X", from: "Facility B",
  to: "Facility A", quantity: 13, distance_km: 13, transit_days: 1,
  receiver_days_before: 4, receiver_days_after: 13.8, waste_avoided: 10,
};
const dashboard = {
  shortages: [{
    facility_id: 1, medicine_id: 1, facility: "Facility A", medicine: "Medicine X", stock: 5,
    daily_demand: 1.25, trend_percent: 0, days_left: 4, lead_time_days: 7, status: "critical",
  }],
  transfers: [proposal], expiry: [], procurement: [], history: [], demo_mode: true,
};
const reply = (body, ok = true) => Promise.resolve({ ok, json: () => Promise.resolve(body) });

beforeEach(() => {
  // jsdom does not implement the native dialog methods.
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  vi.stubGlobal("fetch", vi.fn((url) =>
    url.includes("explain") ? reply({ text: "Stock is low.", source: "rules" }) : reply(dashboard)));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("has no detectable accessibility violations", async () => {
  const { container } = render(<App />);
  await screen.findByText("Facility B");
  // Colour contrast needs a real browser, so it is not checked here.
  const result = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(result.violations).toEqual([]);
});

test("explains a shortage", async () => {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: /why is medicine x/i }));
  expect(await screen.findByText(/stock is low/i)).toBeTruthy();
});

test("sends the approver's name with the decision", async () => {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
  await userEvent.type(screen.getByLabelText("Your name"), "Asha");
  await userEvent.click(screen.getAllByRole("button", { name: "Approve" }).at(-1));
  const [url, options] = fetch.mock.calls.find(([u]) => u.includes("approve"));
  expect(url).toBe("/api/transfers/approve");
  expect(JSON.parse(options.body)).toMatchObject({ quantity: 13, decided_by: "Asha" });
});

test("shows an error when the server cannot be reached", async () => {
  fetch.mockImplementation(() => reply({ detail: "Server unavailable" }, false));
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Server unavailable");
});
