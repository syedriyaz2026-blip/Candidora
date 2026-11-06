import { useEffect, useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function LeavePolicyConfigurator({ visible }: { visible: boolean }) {
  const policies = useQuery<{ items: Row[] }>(visible ? "/people/leave/policies" : "");
  const [selected, setSelected] = useState("");
  const [form, setForm] = useState({
    requires_approval: true,
    grant_frequency: "ANNUAL",
    carry_forward_days: "0",
    weekend_rule: "CALENDAR_DAYS",
    prorate_enabled: false,
    year_end_action: "EXPIRE",
  });
  const { act } = useAction();
  const policy = policies.data?.items.find((row) => row.id === selected);
  useEffect(() => {
    if (policy)
      setForm({
        requires_approval: Boolean(policy.requires_approval),
        grant_frequency: String(policy.grant_frequency || "ANNUAL"),
        carry_forward_days: String(policy.carry_forward_days || 0),
        weekend_rule: String(policy.weekend_rule || "CALENDAR_DAYS"),
        prorate_enabled: Boolean(policy.prorate_enabled),
        year_end_action: String(policy.year_end_action || "EXPIRE"),
      });
  }, [policy]);
  if (!visible) return null;
  return (
    <Panel title="Leave scheme configuration" subtitle="Configure the local leave-scheme rules migrated from the legacy leave administration module.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          if (!policy) return;
          act(async () => {
            await send(
              `/people/leave/policies/${policy.id}`,
              {
                name: policy.name,
                leave_type: policy.leave_type,
                annual_days: Number(policy.annual_days),
                ...form,
                carry_forward_days: Number(form.carry_forward_days),
              },
              "PUT",
            );
            policies.reload();
          }, "Leave scheme updated");
        }}
      >
        <select required aria-label="Leave scheme" value={selected} onChange={(event) => setSelected(event.target.value)}>
          <option value="">Select policy</option>
          {(policies.data?.items || []).map((row) => (
            <option key={row.id} value={row.id}>
              {row.name}
            </option>
          ))}
        </select>
        <label>
          <input type="checkbox" checked={form.requires_approval} onChange={(event) => setForm({ ...form, requires_approval: event.target.checked })} /> Approval required
        </label>
        <select aria-label="Grant frequency" value={form.grant_frequency} onChange={(event) => setForm({ ...form, grant_frequency: event.target.value })}>
          <option value="ANNUAL">Annual</option>
          <option value="MONTHLY">Monthly</option>
          <option value="QUARTERLY">Quarterly</option>
        </select>
        <input type="number" min="0" max="366" aria-label="Carry forward days" value={form.carry_forward_days} onChange={(event) => setForm({ ...form, carry_forward_days: event.target.value })} />
        <select aria-label="Weekend rule" value={form.weekend_rule} onChange={(event) => setForm({ ...form, weekend_rule: event.target.value })}>
          <option value="CALENDAR_DAYS">Calendar days</option>
          <option value="EXCLUDE_WEEKENDS">Exclude weekends</option>
        </select>
        <label>
          <input type="checkbox" checked={form.prorate_enabled} onChange={(event) => setForm({ ...form, prorate_enabled: event.target.checked })} /> Prorate on joining
        </label>
        <select aria-label="Year end action" value={form.year_end_action} onChange={(event) => setForm({ ...form, year_end_action: event.target.value })}>
          <option value="EXPIRE">Expire balance</option>
          <option value="CARRY_FORWARD">Carry forward</option>
        </select>
        <Button type="submit" disabled={!policy}>
          Save scheme rules
        </Button>
      </form>
    </Panel>
  );
}
