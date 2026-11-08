import { useCallback, useEffect, useState } from "react";
import { api, date, send } from "../api";
import { Badge, Button, Empty, Field, PageHeader, Panel } from "../ui";

type SelfServiceData = {
  employee: {
    employee_number: string;
    status: string;
    profile?: Record<string, unknown>;
  };
  leave_policies: Array<{ id: string; name: string; remaining_days: number }>;
  leave_requests: Array<{
    id: string;
    status: string;
    days: number;
    start_date: string;
    end_date: string;
  }>;
  attendance: Array<{
    id: string;
    work_date: string;
    status: string;
    hours: number;
  }>;
  payroll_entries: Array<{
    id: string;
    period_end: string;
    net: number;
    status: string;
  }>;
};
type OnboardingData = { editable: boolean; review: Record<string, any>; status: string };

export function EmployeeSelfService() {
  const [data, setData] = useState<SelfServiceData | null>(null);
  const [error, setError] = useState("");
  const [onboarding, setOnboarding] = useState<OnboardingData | null>(null);
  const [busy, setBusy] = useState(false);
  const [leave, setLeave] = useState({
    policy_id: "",
    start_date: "",
    end_date: "",
    days: "1",
    reason: "",
  });
  const [attendance, setAttendance] = useState({
    work_date: "",
    status: "PRESENT",
    hours: "8",
    note: "",
  });

  const reload = useCallback(async () => {
    try {
      const nextData = await api<SelfServiceData>("/people/self-service");
      setData(nextData);
      try {
        setOnboarding(await api<OnboardingData>("/people/self-service/onboarding"));
      } catch {
        setOnboarding(null);
      }
      setError("");
    } catch (loadError) {
      const message = loadError instanceof Error ? loadError.message : "Unable to load your employee workspace";
      setError(message);
      throw loadError;
    }
  }, []);
  useEffect(() => {
    void reload().catch(() => undefined);
  }, [reload]);

  const action = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await work();
      await reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (error && !data)
    return (
      <Panel title="Employee profile unavailable" subtitle={error}>
        <Button
          busy={busy}
          onClick={() => {
            setBusy(true);
            void reload()
              .catch(() => undefined)
              .finally(() => setBusy(false));
          }}
        >
          Try again
        </Button>
      </Panel>
    );
  if (!data)
    return (
      <div className="app-loading" role="status">
        <p>Loading your employee workspace…</p>
      </div>
    );

  return (
    <>
      <PageHeader eyebrow="AFTER JOINING" title="My employee workspace" description="Manage your own attendance, leave, profile details, documents, and payroll history." />
      {onboarding && <OnboardingPanel data={onboarding} busy={busy} onSave={(values) => action(async () => {
        await send("/people/self-service/onboarding", values, "PUT");
      })} />}
      <div className="metric-grid">
        <div className="metric-card">
          <span>Employee number</span>
          <strong>{data.employee.employee_number}</strong>
          <small>{data.employee.status}</small>
        </div>
        <div className="metric-card">
          <span>Leave balance</span>
          <strong>{data.leave_policies.reduce((n, p) => n + p.remaining_days, 0)}</strong>
          <small>Days remaining</small>
        </div>
        <div className="metric-card">
          <span>Attendance records</span>
          <strong>{data.attendance.length}</strong>
          <small>Recent records</small>
        </div>
        <div className="metric-card">
          <span>Payslips</span>
          <strong>{data.payroll_entries.length}</strong>
          <small>Available payroll entries</small>
        </div>
      </div>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <div className="split-grid">
        <Panel title="Record attendance" subtitle="You can submit only your own attendance.">
          <form
            className="inline-actions"
            onSubmit={(e) => {
              e.preventDefault();
              void action(async () => {
                await send("/people/self-service/attendance", {
                  work_date: new Date(attendance.work_date).toISOString(),
                  status: attendance.status,
                  hours: Number(attendance.hours),
                  note: attendance.note,
                });
                setAttendance({
                  work_date: "",
                  status: "PRESENT",
                  hours: "8",
                  note: "",
                });
              });
            }}
          >
            <Field label="Work date">
              <input required type="date" aria-label="Work date" value={attendance.work_date} onChange={(e) => setAttendance({ ...attendance, work_date: e.target.value })} />
            </Field>
            <Field label="Attendance status">
              <select aria-label="Attendance status" value={attendance.status} onChange={(e) => setAttendance({ ...attendance, status: e.target.value })}>
                <option>PRESENT</option>
                <option>ABSENT</option>
                <option>HALF_DAY</option>
                <option>LEAVE</option>
              </select>
            </Field>
            <Field label="Hours worked">
              <input required type="number" min="0" max="24" step="0.25" aria-label="Hours" value={attendance.hours} onChange={(e) => setAttendance({ ...attendance, hours: e.target.value })} />
            </Field>
            <Field label="Note (optional)" full>
              <input placeholder="Note" aria-label="Attendance note" value={attendance.note} onChange={(e) => setAttendance({ ...attendance, note: e.target.value })} />
            </Field>
            <Button busy={busy} type="submit">
              {busy ? "Submitting…" : "Submit"}
            </Button>
          </form>
        </Panel>
        <Panel title="Request leave" subtitle="Requests go to the company approval workflow.">
          <form
            className="inline-actions"
            onSubmit={(e) => {
              e.preventDefault();
              void action(async () => {
                if (leave.end_date < leave.start_date) {
                  throw new Error("Leave end date cannot be before the start date");
                }
                await send("/people/self-service/leave", {
                  policy_id: leave.policy_id,
                  start_date: new Date(leave.start_date).toISOString(),
                  end_date: new Date(leave.end_date).toISOString(),
                  days: Number(leave.days),
                  reason: leave.reason,
                });
                setLeave({
                  policy_id: "",
                  start_date: "",
                  end_date: "",
                  days: "1",
                  reason: "",
                });
              });
            }}
          >
            <Field label="Leave policy" full>
              <select required aria-label="Leave policy" value={leave.policy_id} onChange={(e) => setLeave({ ...leave, policy_id: e.target.value })}>
                <option value="">Select policy</option>
                {data.leave_policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.remaining_days} left)
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Start date">
              <input required type="date" aria-label="Leave start date" value={leave.start_date} onChange={(e) => setLeave({ ...leave, start_date: e.target.value })} />
            </Field>
            <Field label="End date">
              <input required type="date" aria-label="Leave end date" min={leave.start_date || undefined} value={leave.end_date} onChange={(e) => setLeave({ ...leave, end_date: e.target.value })} />
            </Field>
            <Field label="Leave days">
              <input required type="number" min="0.5" max="365" step="0.5" aria-label="Leave days" value={leave.days} onChange={(e) => setLeave({ ...leave, days: e.target.value })} />
            </Field>
            <Field label="Reason (optional)" full>
              <input placeholder="Reason" aria-label="Leave reason" value={leave.reason} onChange={(e) => setLeave({ ...leave, reason: e.target.value })} />
            </Field>
            <Button busy={busy} type="submit">
              {busy ? "Submitting…" : "Request"}
            </Button>
          </form>
        </Panel>
      </div>
      <Panel title="Recent activity" subtitle="Only records belonging to your linked employee profile are shown.">
        {data.leave_requests.length === 0 ? (
          <Empty title="No leave requests yet" text="Your submitted requests will appear here." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Leave</th>
                  <th>Dates</th>
                  <th>Days</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.leave_requests.map((r) => (
                  <tr key={r.id}>
                    <td>Request</td>
                    <td>
                      {date(r.start_date)} – {date(r.end_date)}
                    </td>
                    <td>{r.days}</td>
                    <td>
                      <Badge>{r.status}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}

function OnboardingPanel({ data, busy, onSave }: { data: OnboardingData; busy: boolean; onSave: (values: Record<string, unknown>) => Promise<void> }) {
  const [form, setForm] = useState(() => ({
    first_name: data.review.first_name || "", last_name: data.review.last_name || "", full_name: data.review.full_name || "",
    father_name: data.review.father_name || "", mobile: data.review.mobile || "", permanent_address: data.review.permanent_address || "",
    present_address: data.review.present_address || "", same_as_permanent_address: Boolean(data.review.same_as_permanent_address),
    joining_date: data.review.joining_date ? String(data.review.joining_date).slice(0, 10) : "", designation: data.review.designation || "",
    department: data.review.department || "", laptop_required: Boolean(data.review.laptop_required),
  }));
  const set = (key: string, value: unknown) => setForm((current) => ({ ...current, [key]: value }));
  return <Panel title="Pre-onboarding details" subtitle={data.editable ? "Complete your joining information before HR confirmation." : "These details are locked after confirmation."}>
    <form className="form-grid" onSubmit={(event) => { event.preventDefault(); void onSave({ ...form, joining_date: form.joining_date ? new Date(`${form.joining_date}T00:00:00Z`).toISOString() : null }); }}>
      <Field label="First name"><input required disabled={!data.editable} value={form.first_name} onChange={(event) => set("first_name", event.target.value)} /></Field>
      <Field label="Last name"><input disabled={!data.editable} value={form.last_name} onChange={(event) => set("last_name", event.target.value)} /></Field>
      <Field label="Full name"><input required disabled={!data.editable} value={form.full_name} onChange={(event) => set("full_name", event.target.value)} /></Field>
      <Field label="Father / parent name"><input disabled={!data.editable} value={form.father_name} onChange={(event) => set("father_name", event.target.value)} /></Field>
      <Field label="Mobile"><input disabled={!data.editable} value={form.mobile} onChange={(event) => set("mobile", event.target.value)} /></Field>
      <Field label="Joining date"><input type="date" disabled={!data.editable} value={form.joining_date} onChange={(event) => set("joining_date", event.target.value)} /></Field>
      <Field label="Designation"><input disabled={!data.editable} value={form.designation} onChange={(event) => set("designation", event.target.value)} /></Field>
      <Field label="Department"><input disabled={!data.editable} value={form.department} onChange={(event) => set("department", event.target.value)} /></Field>
      <Field label="Permanent address" full><textarea disabled={!data.editable} rows={2} value={form.permanent_address} onChange={(event) => set("permanent_address", event.target.value)} /></Field>
      <Field label="Present address" full><textarea disabled={!data.editable || form.same_as_permanent_address} rows={2} value={form.same_as_permanent_address ? form.permanent_address : form.present_address} onChange={(event) => set("present_address", event.target.value)} /></Field>
      <label className="checkbox-row"><input type="checkbox" disabled={!data.editable} checked={form.same_as_permanent_address} onChange={(event) => set("same_as_permanent_address", event.target.checked)} /> Present address is the same as permanent address</label>
      <label className="checkbox-row"><input type="checkbox" disabled={!data.editable} checked={form.laptop_required} onChange={(event) => set("laptop_required", event.target.checked)} /> Laptop required for joining</label>
      {data.editable && <Button busy={busy} type="submit">Save pre-onboarding details</Button>}
    </form>
  </Panel>;
}
