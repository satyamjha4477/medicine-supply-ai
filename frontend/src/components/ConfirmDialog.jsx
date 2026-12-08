import { useEffect, useId, useRef } from "react";

export default function ConfirmDialog({ title, message, confirmLabel, busy, onConfirm, onCancel }) {
  const ref = useRef(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    if (ref.current && !ref.current.open) ref.current.showModal();
  }, []);

  function handleCancel(event) {
    event.preventDefault();
    onCancel();
  }

  return (
    <dialog ref={ref} onCancel={handleCancel} aria-labelledby={titleId} aria-describedby={descId}>
      <h2 id={titleId}>{title}</h2>
      <p id={descId}>{message}</p>
      <div className="actions">
        <button type="button" className="danger" disabled={busy} onClick={onConfirm}>
          {confirmLabel}
        </button>
        <button type="button" className="plain" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </dialog>
  );
}