import DataTable from "./DataTable.jsx";
import Section from "./Section.jsx";

function formatLots(lots) {
  if (!lots?.length) return "—";
  return lots.map((lot) => `${lot.quantity} (${lot.expires_in_days} d)`).join(", ");
}

export default function Transfers({ rows, canApprove, busy, onChoose }) {
  const columns = [
    { header: "Medicine", cell: (p) => p.medicine },
    { header: "From", cell: (p) => p.from },
    { header: "To", cell: (p) => p.to },
    { header: "Units", cell: (p) => p.quantity },
    { header: "Source lots", cell: (p) => formatLots(p.lots) },
    { header: "Distance", cell: (p) => `${p.distance_km} km, ${p.transit_days} d` },
    {
      header: "Receiver's days",
      cell: (p) => (
        <>
          <span>{p.receiver_days_before}</span>
          <span aria-hidden="true"> {"\u2192"} </span>
          <span className="sr-only"> to </span>
          <span>{p.receiver_days_after}</span>
          {p.arrives_after_stockout ? " (arrives after stockout)" : ""}
        </>
      ),
    },
    { header: "Waste avoided", cell: (p) => p.waste_avoided },
    {
      header: "Decision",
      cell: (p) => (
        <span className="actions">
          <button
            type="button"
            disabled={!canApprove || busy}
            aria-label={`Approve transfer of ${p.quantity} ${p.medicine} from ${p.from} to ${p.to}`}
            onClick={() => onChoose({ action: "approve", proposal: p })}
          >
            Approve
          </button>
          <button
            type="button"
            className="plain"
            disabled={!canApprove || busy}
            aria-label={`Reject transfer of ${p.quantity} ${p.medicine} from ${p.from} to ${p.to}`}
            onClick={() => onChoose({ action: "reject", proposal: p })}
          >
            Reject
          </button>
        </span>
      ),
    },
  ];

  return (
    <Section title="Transfer proposals (need approval)">
      {!canApprove && rows.length > 0 && (
        <p className="notice">Sign in as an approver or administrator to approve or reject transfers.</p>
      )}
      <DataTable
        caption="Transfer proposals"
        columns={columns}
        rows={rows}
        rowKey={(p) => `${p.medicine_id}-${p.from_id}-${p.to_id}`}
      />
    </Section>
  );
}