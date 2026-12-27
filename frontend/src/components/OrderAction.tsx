import { useState } from "react";
import type { Action } from "../orders";
import { OrderError } from "../api/orders";
export function OrderAction({
  id,
  action,
  label,
  secondary = false,
  prompt,
}: {
  id: string;
  action?: Action;
  label: string;
  secondary?: boolean;
  prompt?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit() {
    if (!action || busy || !id || (prompt && !window.confirm(prompt))) return;
    setBusy(true);
    setError("");
    try {
      await action(id);
    } catch (reason) {
      setError(
        reason instanceof OrderError
          ? reason.message
          : "Couldn’t verify the result. Check your orders before trying again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        className={secondary ? "action secondary" : "action"}
        disabled={!action || busy || !id}
        onClick={submit}
      >
        {busy ? "Please wait…" : label}
      </button>
      {error && <p role="alert">{error}</p>}
    </>
  );
}
