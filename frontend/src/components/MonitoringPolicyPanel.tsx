import { useEffect, useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

type PolicyResponse = { data: Row };
type CollectionMode = "ATTENDANCE_ONLY" | "WORK_SESSIONS";

export function monitoringSignals(mode: CollectionMode) {
  return mode === "WORK_SESSIONS" ? (["attendance", "work_sessions"] as const) : (["attendance"] as const);
}

export function MonitoringPolicyPanel() {
  const policy = useQuery<PolicyResponse>("/people/monitoring/policy");
  const { act, busy } = useAction();
  const [form, setForm] = useState<{
    collection_mode: CollectionMode;
    consent_required: boolean;
    idle_threshold_minutes: number;
    retention_days: number;
  }>({
    collection_mode: "ATTENDANCE_ONLY",
    consent_required: true,
    idle_threshold_minutes: 15,
    retention_days: 90,
  });
  useEffect(() => {
    if (policy.data?.data) {
      const v = policy.data.data;
      setForm({
        collection_mode: v.collection_mode === "WORK_SESSIONS" ? "WORK_SESSIONS" : "ATTENDANCE_ONLY",
        consent_required: v.consent_required !== false,
        idle_threshold_minutes: Number(v.idle_threshold_minutes || 15),
        retention_days: Number(v.retention_days || 90),
      });
    }
  }, [policy.data]);
  if (policy.loading)
    return (
      <Panel title="Monitoring policy">
        <p>Loading policy…</p>
      </Panel>
    );
  if (policy.error || !policy.data?.data)
    return (
      <Panel title="Monitoring policy">
        <Empty title="Policy unavailable" text={policy.error || "The organization monitoring policy could not be loaded."} />
        <Button variant="secondary" onClick={policy.reload}>
          Try again
        </Button>
      </Panel>
    );
  const current = policy.data.data;
  const save = () =>
    act(async () => {
      await send("/people/monitoring/policy", { ...form, allowed_signals: monitoringSignals(form.collection_mode) }, "PUT");
      policy.reload();
    }, "Monitoring policy saved as draft");
  const publish = () =>
    act(async () => {
      await send("/people/monitoring/policy/publish");
      policy.reload();
    }, "Monitoring policy published");
  return (
    <>
      <Panel title="Monitoring policy" subtitle="Configure visible, consent-based workforce signals for this organization." action={<Badge>{current.status}</Badge>}>
        <div className="form-grid">
          <label>
            Collection mode
            <select
              value={form.collection_mode}
              onChange={(e) =>
                setForm({
                  ...form,
                  collection_mode: e.target.value as CollectionMode,
                })
              }
            >
              <option value="ATTENDANCE_ONLY">Attendance only</option>
              <option value="WORK_SESSIONS">Attendance + work sessions</option>
            </select>
          </label>
          <label>
            Idle threshold (minutes)
            <input
              type="number"
              min="1"
              max="240"
              disabled={form.collection_mode === "ATTENDANCE_ONLY"}
              value={form.idle_threshold_minutes}
              onChange={(e) =>
                setForm({
                  ...form,
                  idle_threshold_minutes: Number(e.target.value),
                })
              }
            />
          </label>
          <label>
            Retention (days)
            <input type="number" min="1" max="3650" value={form.retention_days} onChange={(e) => setForm({ ...form, retention_days: Number(e.target.value) })} />
          </label>
          <label className="checkbox-row">
            <input type="checkbox" checked={form.consent_required} onChange={(e) => setForm({ ...form, consent_required: e.target.checked })} /> Employee consent required
          </label>
        </div>
        <div className="inline-actions">
          <Button busy={busy} onClick={save}>
            Save draft
          </Button>
          <Button variant="secondary" busy={busy} disabled={current.status === "ACTIVE"} onClick={publish}>
            Publish policy
          </Button>
        </div>
      </Panel>
      <Panel title="Privacy boundary" subtitle={`Policy version ${current.version}. These controls are enforced as prohibited collection categories.`}>
        <div className="badge-row">
          {(current.prohibited_signals || []).map((signal: string) => (
            <Badge key={signal}>{signal}</Badge>
          ))}
        </div>
        <p className="muted">No passwords, keystrokes, clipboard contents, private messages, or screen capture are collected by this module.</p>
      </Panel>
    </>
  );
}
