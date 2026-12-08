import { useEffect, useId, useRef, useState } from "react";

// Native <dialog>: keyboard trapping and Escape handling work out of the box.
export default function DecisionDialog({ choice, user, onConfirm, onCancel }) {
  const ref = useRef(null);
  const [reason, setReason] = useState("");
  const [validationError, setValidationError] = useState("");
  const titleId = useId();
  const reasonId = useId();
  const errorId = useId();

  const { action, proposal } = choice;
  const isReject = action === "reject";
  const verb = isReject ? "Reject" : "Approve";

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  function submit(event) {
    event.preventDefault();
    const trimmed = reason.trim();
    if (isReject && trimmed.length < 3) {
      setValidationError("Please enter a brief reason (at least 3 characters) when rejecting.");
      return;
    }
    setValidationError("");
    onConfirm(trimmed || null);
  }

  function handleCancel(event) {
    event.preventDefault();
    onCancel();
  }

  return (
    <dialog ref={ref} onCancel={handleCancel} aria-labelledby={titleId}>
      <form onSubmit={submit} noValidate>
        <h2 id={titleId}>{verb} transfer</h2>
        <p>
          {proposal.quantity} units of {proposal.medicine}, {proposal.from} to {proposal.to} (
          {proposal.transit_days} d transit).
        </p>
        <p>
          Signing off as <strong>{user.name}</strong> ({user.role}).
        </p>
        <label htmlFor={reasonId}>
          {isReject ? "Reason for rejection (required)" : "Clinical note (optional)"}
          <input
            id={reasonId}
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              if (validationError) setValidationError("");
            }}
            maxLength={200}
            required={isReject}
            aria-invalid={validationError ? "true" : undefined}
            aria-describedby={validationError ? errorId : undefined}
          />
        </label>
        {validationError && (
          <p id={errorId} className="field-error" role="alert">
            {validationError}
          </p>
        )}
        <div className="actions">
          <button type="submit">{verb}</button>
          <button type="button" className="plain" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </form>
    </dialog>
  );
}