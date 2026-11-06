import { useState } from "react";
import { api, send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function FinalSettlementDetailsPanel({
  visible,
  exits,
}: {
  visible: boolean;
  exits: Row[];
}) {
  const [selected, setSelected] = useState("");
  const [report, setReport] = useState<Row | null>(null);
  const [form, setForm] = useState({
    gratuity: "0",
    bonus: "0",
    notice_pay: "0",
    deductions: "0",
    notes: "",
  });
  const details = useQuery<any>(
    visible && selected
      ? `/people/exit-cases/${selected}/final-settlement`
      : "",
  );
  const { act, busy } = useAction();
  const current = details.data?.settlement || {};
  if (!visible) return null;
  return (
    <Panel
      title="Final settlement details"
      subtitle="Record F&F components, lock the reviewed result, and retrieve its local report."
    >
      <select
        aria-label="Final settlement case"
        value={selected}
        onChange={(e) => {
          setSelected(e.target.value);
          setReport(null);
        }}
      >
        <option value="">Select exit case</option>
        {exits.map((row) => (
          <option key={row.id} value={row.id}>
            {row.employee_id} · {row.status}
          </option>
        ))}
      </select>
      {selected ? (
        <>
          <div className="list-row">
            <span>Current net settlement</span>
            <Badge>{current.net ?? "Not calculated"}</Badge>
          </div>
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                await send(
                  `/people/exit-cases/${selected}/final-settlement`,
                  Object.fromEntries(
                    Object.entries(form).map(([key, value]) => [
                      key,
                      key === "notes" ? value : Number(value),
                    ]),
                  ),
                  "PUT",
                );
                details.reload();
              }, "Final settlement saved");
            }}
          >
            <input
              type="number"
              min="0"
              aria-label="Gratuity"
              placeholder="Gratuity"
              value={form.gratuity}
              onChange={(e) => setForm({ ...form, gratuity: e.target.value })}
            />
            <input
              type="number"
              min="0"
              aria-label="Bonus"
              placeholder="Bonus"
              value={form.bonus}
              onChange={(e) => setForm({ ...form, bonus: e.target.value })}
            />
            <input
              type="number"
              min="0"
              aria-label="Notice pay"
              placeholder="Notice pay"
              value={form.notice_pay}
              onChange={(e) => setForm({ ...form, notice_pay: e.target.value })}
            />
            <input
              type="number"
              min="0"
              aria-label="Settlement deductions"
              placeholder="Deductions"
              value={form.deductions}
              onChange={(e) => setForm({ ...form, deductions: e.target.value })}
            />
            <input
              aria-label="Settlement notes"
              placeholder="Notes"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
            <Button type="submit" disabled={busy || details.data?.locked}>
              Save details
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy || details.data?.locked}
              onClick={() =>
                act(async () => {
                  await send(
                    `/people/exit-cases/${selected}/final-settlement/lock`,
                    { locked: true, note: "Reviewed in HR" },
                  );
                  details.reload();
                }, "Settlement locked")
              }
            >
              Lock
            </Button>
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() =>
                act(async () => {
                  setReport(
                    await api<Row>(
                      `/people/exit-cases/${selected}/final-settlement/report`,
                    ),
                  );
                }, "Settlement report loaded")
              }
            >
              Report
            </Button>
          </form>
          {report ? (
            <div className="list-row" role="status">
              <span>Report type</span>
              <Badge>{report.report_type}</Badge>
            </div>
          ) : null}
        </>
      ) : (
        <Empty
          title="Select an exit case"
          text="Choose an exit case to maintain its detailed final settlement."
        />
      )}
    </Panel>
  );
}
