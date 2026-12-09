// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App.jsx";

const proposal = {
  medicine_id: 1,
  from_id: 2,
  to_id: 1,
  medicine: "Medicine X",
  from: "Facility B",
  to: "Facility A",
  quantity: 13,
  distance_km: 13,
  transit_days: 1,
  receiver_days_before: 4,
  receiver_days_after: 13.8,
  waste_avoided: 10,
  arrives_after_stockout: false,
  lots: [{ quantity: 10, expires_in_days: 10 }, { quantity: 3, expires_in_days: 200 }],
};

const fullDashboard = {
  shortages: [
    {
      facility_id: 1,
      medicine_id: 1,
      facility: "Facility A",
      medicine: "Medicine X",
      stock: 5,
      in_transit: 0,
      daily_demand: 1.25,
      trend_percent: 20,
      days_left: 4,
      lead_time_days: 7,
      status: "critical",
    },
  ],
  transfers: [proposal],
  expiry: [
    {
      facility: "Facility B",
      medicine: "Medicine X",
      quantity: 40,
      expires_in_days: 10,
      likely_wasted: 10,
      action: "Move surplus to a facility that can use it; pause reordering",
    },
  ],
  procurement: [
    {
      facility_id: 1,
      medicine_id: 1,
      facility: "Facility A",
      medicine: "Medicine X",
      order_quantity: 30,
      lead_time_days: 7,
      safety_stock_days: 5.5,
      days_left: 4,
      urgency: "urgent",
    },
  ],
  open_orders: [
    {
      id: 10,
      facility: "Facility D",
      medicine: "ORS Sachet",
      quantity: 80,
      status: "ordered",
      ordered_by: "Dr. Asha Mehta",
      ordered_on: "2026-12-08",
      expected_arrival: "2026-12-11",
    },
  ],
  history: [
    {
      id: 7,
      medicine: "Medicine Z",
      from: "Facility C",
      to: "Facility A",
      quantity: 12,
      status: "in_transit",
      transit_days: 1,
      arrival_date: "2026-12-09",
      decided_by: "Dr. Asha Mehta",
      decided_on: "2026-12-08",
      reason: "Cover weekend demand",
    },
  ],
  demo_mode: true,
};

const inventoryRows = [
  {
    facility: "Facility A",
    medicine: "Medicine X",
    on_hand: 5,
    in_transit: 0,
    stock: 5,
    earliest_expiry: "2027-04-07",
  },
  {
    facility: "Facility B",
    medicine: "Medicine X",
    on_hand: 100,
    in_transit: 0,
    stock: 100,
    earliest_expiry: "2026-12-18",
  },
];

const reply = (body, ok = true) =>
  Promise.resolve({ ok, json: () => Promise.resolve(body) });

function mockApi({ user = null, dashboard = fullDashboard } = {}) {
  let currentUser = user;
  return vi.fn((url, options) => {
    if (url.includes("/api/auth/me")) {
      return reply({ authenticated: Boolean(currentUser), user: currentUser, demo_mode: true });
    }
    if (url.includes("/api/auth/login")) {
      const { username } = JSON.parse(options.body);
      if (username === "bad") return reply({ detail: "Invalid username or password." }, false);
      currentUser =
        username === "admin"
          ? { username: "admin", name: "Chief Pharmacist Admin", role: "admin" }
          : { username: "asha", name: "Dr. Asha Mehta", role: "approver" };
      return reply(currentUser);
    }
    if (url.includes("/api/auth/logout")) {
      currentUser = null;
      return reply({ status: "signed_out" });
    }
    if (url.includes("/api/inventory")) return reply(inventoryRows);
    if (url.includes("/api/explain/")) return reply({ text: "Stock is low.", source: "rules" });
    if (url.includes("/api/transfers/approve")) return reply({ id: 8, status: "in_transit" });
    if (url.includes("/api/transfers/reject")) return reply({ id: 9, status: "rejected" });
    if (url.includes("/api/transfers/7/receive")) return reply({ id: 7, status: "received" });
    if (url.includes("/api/procurement/order")) return reply({ id: 11, status: "ordered" });
    if (url.includes("/api/demo/reset")) return reply({ status: "reset" });
    return reply(dashboard);
  });
}

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  vi.stubGlobal("fetch", mockApi());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("has no detectable accessibility violations across all populated sections", async () => {
  vi.stubGlobal(
    "fetch",
    mockApi({ user: { username: "admin", name: "Chief Pharmacist Admin", role: "admin" } })
  );
  const { container } = render(<App />);
  await screen.findByText("Cover weekend demand");
  const result = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(result.violations).toEqual([]);
});

test("explains a shortage and renders lot details", async () => {
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: /why is medicine x/i }));
  expect(await screen.findByText(/stock is low/i)).toBeTruthy();
  expect(screen.getByText("10 (10 d), 3 (200 d)")).toBeTruthy();
});

test("signs in as approver, approves transfer, places PO, and marks delivery received", async () => {
  const fetchMock = mockApi();
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  // Unauthenticated users see disabled Approve buttons.
  const approveRowBtn = await screen.findByRole("button", {
    name: /approve transfer of 13 medicine x from facility b to facility a/i,
  });
  expect(approveRowBtn.disabled).toBe(true);

  // Sign in using Demo Approver helper button.
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await userEvent.click(screen.getByRole("button", { name: "Demo Approver" }));
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  expect(await screen.findByText(/^dr\. asha mehta \(approver\)$/i)).toBeTruthy();

  // Approve transfer with clinical note.
  await userEvent.click(
    screen.getByRole("button", {
      name: /approve transfer of 13 medicine x from facility b to facility a/i,
    })
  );
  await userEvent.type(screen.getByLabelText(/clinical note/i), "Verified batch");
  await userEvent.click(screen.getByRole("button", { name: /^approve$/i }));
  const approveCall = fetchMock.mock.calls.find(([u]) => u.includes("/api/transfers/approve"));
  expect(approveCall[1].headers["X-Requested-With"]).toBe("fetch");
  expect(JSON.parse(approveCall[1].body)).toMatchObject({
    quantity: 13,
    reason: "Verified batch",
  });

  // Place purchase order.
  await userEvent.click(
    screen.getByRole("button", { name: /place purchase order for 30 medicine x/i })
  );
  expect(fetchMock.mock.calls.some(([u]) => u.includes("/api/procurement/order"))).toBe(true);

  // Mark in-transit delivery received.
  await userEvent.click(screen.getByRole("button", { name: /mark transfer of 12 medicine z/i }));
  expect(fetchMock.mock.calls.some(([u]) => u.includes("/api/transfers/7/receive"))).toBe(true);
});

test("validates required rejection reason and restores focus on cancel", async () => {
  const fetchMock = mockApi({
    user: { username: "asha", name: "Dr. Asha Mehta", role: "approver" },
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  const rejectBtn = await screen.findByRole("button", {
    name: /reject transfer of 13 medicine x/i,
  });
  await userEvent.click(rejectBtn);

  // Submitting blank reason shows inline validation error.
  await userEvent.click(screen.getByRole("button", { name: /^reject$/i }));
  expect(screen.getByRole("alert").textContent).toMatch(/brief reason/i);

  // Cancelling closes dialog and restores focus to the triggering button.
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(document.activeElement).toBe(rejectBtn);

  // Submitting valid rejection reason succeeds.
  await userEvent.click(rejectBtn);
  await userEvent.type(screen.getByLabelText(/reason for rejection/i), "Cold chain broken");
  await userEvent.click(screen.getByRole("button", { name: /^reject$/i }));
  const rejectCall = fetchMock.mock.calls.find(([u]) => u.includes("/api/transfers/reject"));
  expect(JSON.parse(rejectCall[1].body)).toMatchObject({ reason: "Cold chain broken" });
});

test("admin can reset demo data via accessible confirm dialog and filter inventory", async () => {
  const fetchMock = mockApi({
    user: { username: "admin", name: "Chief Pharmacist Admin", role: "admin" },
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  await userEvent.click(await screen.findByRole("button", { name: "Reset demo data" }));
  await userEvent.click(screen.getByRole("button", { name: "Reset data" }));
  expect(fetchMock.mock.calls.some(([u]) => u.includes("/api/demo/reset"))).toBe(true);

  // Filter network inventory table.
  const search = screen.getByLabelText(/filter by facility or medicine/i);
  await userEvent.type(search, "Facility B");
  expect(screen.getByText("2026-12-18")).toBeTruthy();
  expect(screen.queryByText("2027-04-07")).toBeNull();

  // Sign out.
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("button", { name: "Sign in" })).toBeTruthy();
});

test("shows an error when the server cannot be reached", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => reply({ detail: "Server unavailable" }, false))
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe("Server unavailable");
});

test("validates login inputs, handles failed login, and cancels auth/reset dialogs", async () => {
  const fetchMock = mockApi();
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  const signInBtn = await screen.findByRole("button", { name: "Sign in" });
  await userEvent.click(signInBtn);

  // Short/blank credentials trigger inline validation.
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  expect(screen.getByRole("alert").textContent).toMatch(/valid username and password/i);

  // Invalid credentials surface server error.
  await userEvent.type(screen.getByLabelText("Username"), "bad");
  await userEvent.type(screen.getByLabelText("Password"), "wrongpass");
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  expect(await screen.findByText(/invalid username or password/i)).toBeTruthy();

  // Cancel closes auth dialog and restores focus.
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(document.activeElement).toBe(signInBtn);
});
test("covers auth validation, demo quick-fill buttons, failed login, and dialog cancel", async () => {
  const fetchMock = mockApi();
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  const signInBtn = await screen.findByRole("button", { name: "Sign in" });
  await userEvent.click(signInBtn);

  // Blank submit triggers client validation.
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  expect(screen.getByRole("alert").textContent).toMatch(/valid username and password/i);

  // Exercise Demo Admin and Demo Viewer quick-fill buttons.
  await userEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
  expect(screen.getByLabelText("Username").value).toBe("admin");
  await userEvent.click(screen.getByRole("button", { name: "Demo Viewer" }));
  expect(screen.getByLabelText("Username").value).toBe("viewer");

  // Failed login displays server error.
  await userEvent.clear(screen.getByLabelText("Username"));
  await userEvent.type(screen.getByLabelText("Username"), "bad");
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  expect(await screen.findByText(/invalid username or password/i)).toBeTruthy();

  // Cancel closes AuthDialog and restores focus.
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(document.activeElement).toBe(signInBtn);

  // Sign in as admin, open ConfirmDialog, and cancel it to verify focus restoration.
  await userEvent.click(signInBtn);
  await userEvent.click(screen.getByRole("button", { name: "Demo Admin" }));
  await userEvent.click(screen.getAllByRole("button", { name: "Sign in" }).at(-1));
  const resetBtn = await screen.findByRole("button", { name: "Reset demo data" });
  await userEvent.click(resetBtn);
  await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(document.activeElement).toBe(resetBtn);
});