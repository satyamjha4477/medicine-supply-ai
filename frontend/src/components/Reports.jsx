import DataTable from "./DataTable.jsx";
import Section from "./Section.jsx";

// The three read-only tables.
const column = (header, key) => ({ header, cell: (row) => row[key] });

const PROCUREMENT = [
  column("Facility", "facility"),
  column("Medicine", "medicine"),
  column("Order units", "order_quantity"),
  column("Days left", "days_left"),
  { header: "Lead time", cell: (o) => `${o.lead_time_days} d` },
  { header: "Urgency", cell: (o) => <span className={o.urgency}>{o.urgency}</span> },
];

const EXPIRY = [
  column("Facility", "facility"),
  column("Medicine", "medicine"),
  column("Batch units", "quantity"),
  { header: "Expires in", cell: (e) => `${e.expires_in_days} d` },
  column("Likely wasted", "likely_wasted"),
  column("Action", "action"),
];

const HISTORY = [
  column("Medicine", "medicine"),
  column("From", "from"),
  column("To", "to"),
  column("Units", "quantity"),
  column("Decision", "status"),
  column("By", "decided_by"),
];

export default function Reports({ procurement, expiry, history }) {
  return (
    <>
      <Section title="Purchase recommendations">
        <DataTable caption="Purchase recommendations" columns={PROCUREMENT} rows={procurement} />
      </Section>
      <Section title="Expiry risk">
        <DataTable caption="Expiry risk" columns={EXPIRY} rows={expiry} />
      </Section>
      <Section title="Decision history">
        <DataTable caption="Decision history" columns={HISTORY} rows={history} />
      </Section>
    </>
  );
}
