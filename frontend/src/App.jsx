import { useCallback, useEffect, useRef, useState } from "react";
import {
  decide,
  getAuthMe,
  getDashboard,
  getInventory,
  login,
  logout,
  placePurchaseOrder,
  receiveTransfer,
  resetDemo,
} from "./api.js";
import AuthDialog from "./components/AuthDialog.jsx";
import ConfirmDialog from "./components/ConfirmDialog.jsx";
import DecisionDialog from "./components/DecisionDialog.jsx";
import Reports from "./components/Reports.jsx";
import Shortages from "./components/Shortages.jsx";
import Transfers from "./components/Transfers.jsx";
import { summarise } from "./summary.js";

export default function App() {
  const [data, setData] = useState(null);
  const [inventory, setInventory] = useState([]);
  const [user, setUser] = useState(null);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [choice, setChoice] = useState(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [version, setVersion] = useState(0);

  const openerRef = useRef(null);
  const hasDialog = Boolean(choice || authOpen || confirmReset);

  useEffect(() => {
    if (!hasDialog && openerRef.current instanceof HTMLElement && openerRef.current.isConnected) {
      openerRef.current.focus();
      openerRef.current = null;
    }
  }, [hasDialog]);

  const load = useCallback(async (preserveError = false) => {
    try {
      const [dashboard, stock, auth] = await Promise.all([
        getDashboard(),
        getInventory(),
        getAuthMe(),
      ]);
      setData(dashboard);
      setInventory(stock);
      setUser(auth.user);
    } catch (err) {
      if (!preserveError) setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function openDialog(setter) {
    openerRef.current = document.activeElement;
    setter(true);
  }

  function openDecision(nextChoice) {
    openerRef.current = document.activeElement;
    setChoice(nextChoice);
  }

  async function runMutation(action, successMessage) {
    setError("");
    setStatusMessage("");
    setBusy(true);
    let failed = false;
    try {
      await action();
      setStatusMessage(successMessage);
    } catch (err) {
      failed = true;
      setError(err.message);
    } finally {
      setBusy(false);
    }
    setVersion((v) => v + 1);
    await load(failed);
  }

  async function handleLogin(username, password) {
    setBusy(true);
    try {
      const signedIn = await login(username, password);
      setUser(signedIn);
      setAuthOpen(false);
      setError("");
      setStatusMessage(`Signed in as ${signedIn.name} (${signedIn.role}).`);
    } finally {
      setBusy(false);
    }
  }

  function handleLogout() {
    runMutation(logout, "Signed out.");
  }

  function confirmDecision(reason) {
    const { action, proposal } = choice;
    setChoice(null);
    const msg =
      action === "approve"
        ? `Approved transfer of ${proposal.quantity} ${proposal.medicine} (marked in transit).`
        : `Rejected transfer of ${proposal.quantity} ${proposal.medicine}.`;
    runMutation(() => decide(action, proposal, reason), msg);
  }

  function handleReceive(transfer) {
    runMutation(
      () => receiveTransfer(transfer.id),
      `Marked ${transfer.quantity} ${transfer.medicine} as received at ${transfer.to}.`
    );
  }

  function handleOrder(order) {
    runMutation(
      () => placePurchaseOrder(order),
      `Placed purchase order for ${order.order_quantity} ${order.medicine} at ${order.facility}.`
    );
  }

  function handleResetConfirmed() {
    setConfirmReset(false);
    runMutation(resetDemo, "Demo data reset.");
  }

  const canApprove = user?.role === "approver" || user?.role === "admin";
  const isAdmin = user?.role === "admin";

  return (
    <>
      <a className="skip" href="#content">Skip to content</a>
      <header>
        <h1>Medicine Supply Intelligence</h1>
        <div className="header-controls">
          {user ? (
            <>
              <span className="user-badge">{user.name} ({user.role})</span>
              <button type="button" className="plain" disabled={busy} onClick={handleLogout}>
                Sign out
              </button>
            </>
          ) : (
            <button type="button" className="plain" onClick={() => openDialog(setAuthOpen)}>
              Sign in
            </button>
          )}
          {data?.demo_mode && isAdmin && (
            <button
              type="button"
              className="plain"
              disabled={busy}
              onClick={() => openDialog(setConfirmReset)}
            >
              Reset demo data
            </button>
          )}
        </div>
      </header>
      <main id="content" tabIndex={-1} aria-busy={busy}>
        {error && <p className="error" role="alert">{error}</p>}
        <p className={statusMessage ? "status-banner" : "sr-only"} role="status" aria-live="polite">
          {statusMessage}
        </p>
        {!data ? (
          <p role="status">Loading...</p>
        ) : (
          <>
            <ul className="cards" aria-label="Key supply metrics">
              {summarise(data).map(([label, value]) => (
                <li key={label}><strong>{value}</strong>{label}</li>
              ))}
            </ul>
            <Shortages key={version} rows={data.shortages} />
            <Transfers
              rows={data.transfers}
              canApprove={canApprove}
              busy={busy}
              onChoose={openDecision}
            />
            <Reports
              procurement={data.procurement}
              openOrders={data.open_orders || []}
              expiry={data.expiry}
              history={data.history}
              inventory={inventory}
              canApprove={canApprove}
              busy={busy}
              onOrder={handleOrder}
              onReceive={handleReceive}
            />
          </>
        )}
      </main>
      <p>All data is simulated. This is a decision-support prototype, not a medical system.</p>
      {choice && user && (
        <DecisionDialog
        choice={choice}
        user={user}
        onConfirm={confirmDecision}
        onCancel={() => setChoice(null)}
        />
      )}
      {authOpen && (
        <AuthDialog
        demoMode={Boolean(data?.demo_mode)}
        busy={busy}
        onLogin={handleLogin}
        onCancel={() => setAuthOpen(false)}
        />
      )}
      {confirmReset && (
        <ConfirmDialog
          title="Reset demo data"
          message="This will clear all approvals, purchase orders, and history and restore the default simulated scenario."
          confirmLabel="Reset data"
          busy={busy}
          onConfirm={handleResetConfirmed}
          onCancel={() => setConfirmReset(false)}
        />
      )}
    </>
  );
}