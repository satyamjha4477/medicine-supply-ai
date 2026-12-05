import { useCallback, useEffect, useState } from "react";
import { decide, getDashboard, resetDemo } from "./api.js";
import DecisionDialog from "./components/DecisionDialog.jsx";
import Reports from "./components/Reports.jsx";
import Shortages from "./components/Shortages.jsx";
import Transfers from "./components/Transfers.jsx";
import { summarise } from "./summary.js";

export default function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [choice, setChoice] = useState(null); // transfer waiting for a name
  const [version, setVersion] = useState(0); // bumped to clear old explanations

  const load = useCallback(async () => {
    try {
      setData(await getDashboard());
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Runs a change, shows any error, then fetches fresh numbers.
  async function change(action) {
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e.message);
    }
    setVersion((v) => v + 1);
    await load();
  }

  function confirmDecision(name) {
    const { action, proposal } = choice;
    setChoice(null);
    change(() => decide(action, proposal, name));
  }

  function reset() {
    if (window.confirm("Reset all demo data?")) change(resetDemo);
  }

  return (
    <>
      <a className="skip" href="#content">Skip to content</a>
      <header>
        <h1>Medicine Supply Intelligence</h1>
        {data?.demo_mode && (
          <button className="plain" onClick={reset}>Reset demo data</button>
        )}
      </header>
      <main id="content" tabIndex={-1}>
        {error && <p className="error" role="alert">{error}</p>}
        {!data ? (
          <p role="status">Loading...</p>
        ) : (
          <>
            <ul className="cards">
              {summarise(data).map(([label, value]) => (
                <li key={label}><strong>{value}</strong>{label}</li>
              ))}
            </ul>
            <Shortages key={version} rows={data.shortages} />
            <Transfers rows={data.transfers} onChoose={setChoice} />
            <Reports {...data} />
          </>
        )}
        <p>All data is simulated. This is a decision-support prototype, not a medical system.</p>
      </main>
      {choice && (
        <DecisionDialog choice={choice} onConfirm={confirmDecision} onCancel={() => setChoice(null)} />
      )}
    </>
  );
}
