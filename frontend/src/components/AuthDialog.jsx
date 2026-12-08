import { useEffect, useId, useRef, useState } from "react";

export default function AuthDialog({ demoMode, busy, onLogin, onCancel }) {
  const ref = useRef(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const titleId = useId();
  const userId = useId();
  const passId = useId();
  const errorId = useId();

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  async function submit(event) {
    event.preventDefault();
    const u = username.trim();
    if (u.length < 2 || password.length < 4) {
      setError("Enter a valid username and password.");
      return;
    }
    setError("");
    try {
      await onLogin(u, password);
    } catch (err) {
      setError(err.message);
    }
  }

  function handleCancel(event) {
    event.preventDefault();
    onCancel();
  }

  return (
    <dialog ref={ref} onCancel={handleCancel} aria-labelledby={titleId}>
      <form onSubmit={submit} noValidate>
        <h2 id={titleId}>Staff sign in</h2>
        {demoMode && (
          <div className="demo-hints">
            <button
              type="button"
              className="plain"
              onClick={() => { setUsername("asha"); setPassword("pharmacist123"); setError(""); }}
            >
              Demo Approver
            </button>
            <button
              type="button"
              className="plain"
              onClick={() => { setUsername("admin"); setPassword("admin123"); setError(""); }}
            >
              Demo Admin
            </button>
            <button
              type="button"
              className="plain"
              onClick={() => { setUsername("viewer"); setPassword("viewer123"); setError(""); }}
            >
              Demo Viewer
            </button>
          </div>
        )}
        <label htmlFor={userId}>
          Username
          <input
            id={userId}
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            required
            aria-invalid={error ? "true" : undefined}
            aria-describedby={error ? errorId : undefined}
          />
        </label>
        <label htmlFor={passId}>
          Password
          <input
            id={passId}
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="current-password"
            required
            aria-invalid={error ? "true" : undefined}
            aria-describedby={error ? errorId : undefined}
          />
        </label>
        {error && (
          <p id={errorId} className="field-error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="submit" disabled={busy}>Sign in</button>
          <button type="button" className="plain" onClick={onCancel}>Cancel</button>
        </div>
      </form>
    </dialog>
  );
}