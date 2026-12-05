import { useEffect, useRef, useState } from "react";

// Native <dialog>: keyboard focus and the Escape key work without extra code.
export default function DecisionDialog({ choice, onConfirm, onCancel }) {
  const ref = useRef(null);
  const [name, setName] = useState("");
  const { action, proposal } = choice;

  useEffect(() => {
    if (!ref.current.open) ref.current.showModal();
  }, []);

  function submit(event) {
    event.preventDefault();
    onConfirm(name.trim());
  }

  const verb = action === "approve" ? "Approve" : "Reject";
  return (
    <dialog ref={ref} onClose={onCancel} aria-labelledby="dialog-title">
      <form onSubmit={submit}>
        <h2 id="dialog-title">{verb} transfer</h2>
        <p>
          {proposal.quantity} units of {proposal.medicine}, {proposal.from} to {proposal.to}.
        </p>
        <label>
          Your name
          <input value={name} onChange={(e) => setName(e.target.value)}
            required minLength={2} maxLength={60} />
        </label>
        <div className="actions">
          <button type="submit">{verb}</button>
          <button type="button" className="plain" onClick={onCancel}>Cancel</button>
        </div>
      </form>
    </dialog>
  );
}
