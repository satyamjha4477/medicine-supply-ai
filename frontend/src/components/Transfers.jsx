import DataTable from "./DataTable.jsx";
import Section from "./Section.jsx";

export default function Transfers({ rows, onChoose }) {
  const columns = [
    { header: "Medicine", cell: (p) => p.medicine },
    { header: "From", cell: (p) => p.from },
    { header: "To", cell: (p) => p.to },
    { header: "Units", cell: (p) => p.quantity },
    { header: "Distance", cell: (p) => `${p.distance_km} km, ${p.transit_days} d` },
    {
      header: "Receiver's days",
      cell: (p) =>
        `${p.receiver_days_before} → ${p.receiver_days_after}` +
        (p.arrives_after_stockout ? " (arrives after stockout)" : ""),
    },
    { header: "Waste avoided", cell: (p) => p.waste_avoided },
    {
      header: "Decision",
      cell: (p) => (
        <span className="actions">
          <button onClick={() => onChoose({ action: "approve", proposal: p })}>Approve</button>
          <button className="plain" onClick={() => onChoose({ action: "reject", proposal: p })}>
            Reject
          </button>
        </span>
      ),
    },
  ];
  return (
    <Section title="Transfer proposals (need approval)">
      <DataTable caption="Transfer proposals" columns={columns} rows={rows} />
    </Section>
  );
}
