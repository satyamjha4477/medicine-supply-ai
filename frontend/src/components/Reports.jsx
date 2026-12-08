import { useId, useState } from "react";
import DataTable from "./DataTable.jsx";
import Section from "./Section.jsx";

const column = (header, key) => ({ header, cell: (row) => row[key] });

const EXPIRY = [
  column("Facility", "facility"),
  column("Medicine", "medicine"),
  column("Batch units", "quantity"),
  { header: "Expires in", cell: (e) => `${e.expires_in_days} d` },
  column("Likely wasted", "likely_wasted"),
  column("Action", "action"),
];

const OPEN_ORDERS = [
  column("Facility", "facility"),
  column("Medicine", "medicine"),
  column("Units", "quantity"),
  column("Ordered by", "ordered_by"),
  column("Ordered on", "ordered_on"),
  column("Expected arrival", "expected_arrival"),
];

const INVENTORY = [
  column("Facility", "facility"),
  column("Medicine", "medicine"),
  column("On hand", "on_hand"),
  column("In transit", "in_transit"),
  column("Total", "stock"),
  column("Earliest expiry", "earliest_expiry"),
];

export default function Reports({
  procurement,
  openOrders,
  expiry,
  history,
  inventory,
  canApprove,
  busy,
  onOrder,
  onReceive,
}) {
  const [filter, setFilter] = useState("");
  const filterId = useId();

  const procurementCols = [
    column("Facility", "facility"),
    column("Medicine", "medicine"),
    column("Order units", "order_quantity"),
    column("Days left", "days_left"),
    { header: "Lead time", cell: (o) => `${o.lead_time_days} d` },
    { header: "Safety stock", cell: (o) => `${o.safety_stock_days} d` },
    { header: "Urgency", cell: (o) => <span className={o.urgency}>{o.urgency}</span> },
    {
      header: "Action",
      cell: (o) => (
        <button
          type="button"
          className="plain"
          disabled={!canApprove || busy}
          aria-label={`Place purchase order for ${o.order_quantity} ${o.medicine} at ${o.facility}`}
          onClick={() => onOrder(o)}
        >
          Place order
        </button>
      ),
    },
  ];

  const historyCols = [
    column("Medicine", "medicine"),
    column("From", "from"),
    column("To", "to"),
    column("Units", "quantity"),
    {
      header: "Status",
      cell: (h) => (
        <span className={h.status === "in_transit" ? "in-transit" : h.status}>
          {h.status.replace("_", " ")}
        </span>
      ),
    },
    column("By", "decided_by"),
    column("Decided on", "decided_on"),
    { header: "Arrival", cell: (h) => h.arrival_date || "—" },
    { header: "Note", cell: (h) => h.reason || "—" },
    {
      header: "Action",
      cell: (h) =>
        h.status === "in_transit" ? (
          <button
            type="button"
            className="plain"
            disabled={!canApprove || busy}
            aria-label={`Mark transfer of ${h.quantity} ${h.medicine} from ${h.from} to ${h.to} as received`}
            onClick={() => onReceive(h)}
          >
            Mark received
          </button>
        ) : (
          "—"
        ),
    },
  ];

  const query = filter.trim().toLowerCase();
  const filteredInventory = query
    ? inventory.filter(
        (item) =>
          item.facility.toLowerCase().includes(query) ||
          item.medicine.toLowerCase().includes(query)
      )
    : inventory;

  return (
    <>
      <Section title="Purchase recommendations">
        <DataTable
          caption="Purchase recommendations"
          columns={procurementCols}
          rows={procurement}
          rowKey={(o) => `${o.facility_id}-${o.medicine_id}`}
        />
      </Section>
      <Section title="Open purchase orders">
        <DataTable
          caption="Open purchase orders"
          columns={OPEN_ORDERS}
          rows={openOrders}
          rowKey={(po) => po.id}
        />
      </Section>
      <Section title="Expiry risk">
        <DataTable
          caption="Expiry risk"
          columns={EXPIRY}
          rows={expiry}
          rowKey={(e, idx) => `${e.facility}-${e.medicine}-${e.expires_in_days}-${idx}`}
        />
      </Section>
      <Section title="Decision history">
        <DataTable
          caption="Decision history"
          columns={historyCols}
          rows={history}
          rowKey={(h) => h.id}
        />
      </Section>
      <Section title="Network inventory">
        <div className="filter-bar">
          <label htmlFor={filterId}>
            Filter by facility or medicine
            <input
              id={filterId}
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="e.g. Facility A or Medicine X"
            />
          </label>
        </div>
        <DataTable
          caption="Network inventory"
          columns={INVENTORY}
          rows={filteredInventory}
          rowKey={(item) => `${item.facility}-${item.medicine}`}
        />
      </Section>
    </>
  );
}