import { useEffect, useRef, useState } from "react";
import { getExplanation } from "../api.js";
import DataTable from "./DataTable.jsx";
import Section from "./Section.jsx";

export default function Shortages({ rows }) {
  const [explanation, setExplanation] = useState("");
  const controllerRef = useRef(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  async function explain(row) {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;

    setExplanation("Analysing...");
    try {
      const data = await getExplanation(row.facility_id, row.medicine_id, controller.signal);
      if (controller.signal.aborted) return;
      const author = data.source === "gemini" ? "Gemini AI" : "built-in rules";
      setExplanation(`${row.facility}, ${row.medicine}: ${data.text} (Written by ${author})`);
    } catch (error) {
      if (error.name === "AbortError") return;
      setExplanation(error.message);
    }
  }

  const columns = [
    { header: "Facility", cell: (s) => s.facility },
    { header: "Medicine", cell: (s) => s.medicine },
    { header: "On hand", cell: (s) => s.stock },
    { header: "In transit", cell: (s) => s.in_transit ?? 0 },
    { header: "Per day", cell: (s) => s.daily_demand },
    { header: "Trend", cell: (s) => `${s.trend_percent > 0 ? "+" : ""}${s.trend_percent}%` },
    { header: "Days left", cell: (s) => s.days_left },
    { header: "Lead time", cell: (s) => `${s.lead_time_days} d` },
    { header: "Status", cell: (s) => <span className={s.status}>{s.status}</span> },
    {
      header: "Explain",
      cell: (s) => (
        <button
          type="button"
          className="plain"
          onClick={() => explain(s)}
          aria-label={`Why is ${s.medicine} short at ${s.facility}?`}
        >
          Why?
        </button>
      ),
    },
  ];

  return (
    <Section title="Predicted stockouts">
      <p className={explanation ? "explanation" : "sr-only"} aria-live="polite">
        {explanation}
      </p>
      <DataTable
        caption="Predicted stockouts"
        columns={columns}
        rows={rows}
        rowKey={(s) => `${s.facility_id}-${s.medicine_id}`}
      />
    </Section>
  );
}