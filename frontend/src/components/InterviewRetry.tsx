import { useState } from "react";
import { send } from "../api";
import { Button } from "../ui";

export function InterviewAttemptLabel({ attempt = 1, historical = false }: { attempt?: number; historical?: boolean }) {
  return <span>Attempt {attempt}{historical ? " · Previous attempt (read only)" : ""}</span>;
}

export function InterviewRetry({ endpoint, status, attempt = 1, onRefresh }: {
  endpoint: string; status: string; attempt?: number; onRefresh: () => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [authorized, setAuthorized] = useState(false);
  if (!["FAILED", "EXPIRED", "CANCELLED", "NO_SHOW"].includes(status)) return null;
  async function authorize() {
    setBusy(true);
    setError("");
    try {
      await send(endpoint, { reason: reason.trim() });
      setAuthorized(true);
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry authorization failed");
    } finally {
      setBusy(false);
    }
  }
  return <div className="review-controls">
    <p className="muted">Authorize attempt {attempt + 1}. Previous answers and reviews remain available.</p>
    <textarea aria-label="Retry authorization reason" value={reason} maxLength={2000} rows={2}
      disabled={busy || authorized} onChange={(event) => setReason(event.target.value)} placeholder="Reason for another attempt" />
    <Button variant="secondary" busy={busy} disabled={busy || authorized || reason.trim().length < 3} onClick={() => void authorize()}>
      {authorized ? "Retry authorized" : "Authorize new attempt"}
    </Button>
    {authorized && <p role="status">A new interview attempt is available to the candidate.</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
