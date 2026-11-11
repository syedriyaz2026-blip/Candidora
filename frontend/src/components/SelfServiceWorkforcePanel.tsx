import { useState } from "react";
import { date, send } from "../api";
import { Badge, Button, Empty, Field, Panel, useAction, useQuery } from "../ui";

type Attendance = { id: string; work_date: string; status: string; hours: number };
type Review = { id: string; cycle_id: string; goals: Record<string, unknown>; rating: number | null; status: string };
type Workforce = {
  attendance: Attendance[];
  attendance_regularizations: { id: string; attendance_id: string; requested_status: string; requested_hours: number; status: string; decision_note: string }[];
  leave_requests: { id: string; start_date: string; end_date: string; days: number; status: string }[];
  performance_reviews: Review[];
  exit_cases: { id: string; last_working_day: string | null; status: string }[];
  assets: { id: string; asset_code: string; asset_type: string; status: string }[];
  shifts: { id: string; name: string; start_time: string; end_time: string; effective_from: string; effective_to: string | null }[];
};

export function SelfServiceWorkforcePanel({ visible, onSaved }: { visible: boolean; onSaved?: () => void }) {
  const self = useQuery<Workforce>(visible ? "/people/self-service" : "");
  const [attendance, setAttendance] = useState<Attendance | null>(null);
  const [review, setReview] = useState<Review | null>(null);
  const { act, busy } = useAction();
  const reload = () => { self.reload(); onSaved?.(); };
  if (!visible) return null;
  if (self.error) return <Panel title="My workforce activity"><p role="alert">{self.error}</p><Button onClick={self.reload}>Retry activity</Button></Panel>;
  if (self.loading) return <p role="status">Loading workforce activity…</p>;
  const data = self.data;
  return <>
    <Panel title="My attendance and corrections" subtitle="Request corrections for your own records. HR approval applies the change.">
      {data?.attendance?.length ? <div className="table-wrap"><table><thead><tr><th>Date</th><th>Status</th><th>Hours</th><th>Action</th></tr></thead><tbody>
        {data.attendance.map(row => <tr key={row.id}><td>{date(row.work_date)}</td><td><Badge>{row.status}</Badge></td><td>{row.hours}</td><td>
          <Button disabled={busy || data.attendance_regularizations?.some(request => request.attendance_id === row.id && request.status === "PENDING")} onClick={() => setAttendance(row)}>Request correction</Button>
        </td></tr>)}
      </tbody></table></div> : <Empty title="No attendance records" text="Submit attendance to see your records here." />}
      {attendance && <AttendanceCorrection key={attendance.id} record={attendance} onClose={() => setAttendance(null)} onSaved={() => { setAttendance(null); reload(); }} />}
      {data?.attendance_regularizations?.map(row => <div className="list-row" key={row.id}><span>{row.requested_status} · {row.requested_hours} hours {row.decision_note && `· ${row.decision_note}`}</span><Badge>{row.status}</Badge></div>)}
    </Panel>
    <Panel title="My leave requests" subtitle="Withdraw pending requests or cancel approved leave. Your balance updates after cancellation.">
      {data?.leave_requests?.length ? <div className="table-wrap"><table><thead><tr><th>Dates</th><th>Days</th><th>Status</th><th>Action</th></tr></thead><tbody>
        {data.leave_requests.map(row => <tr key={row.id}><td>{date(row.start_date)} – {date(row.end_date)}</td><td>{row.days}</td><td><Badge>{row.status}</Badge></td><td>
          {["PENDING", "APPROVED"].includes(row.status) && <Button busy={busy} onClick={() => act(async () => {
            await send(`/people/leave/${row.id}/${row.status === "PENDING" ? "withdraw" : "cancel"}`); reload();
          }, "Leave request updated")}>{row.status === "PENDING" ? "Withdraw leave" : "Cancel leave"}</Button>}
        </td></tr>)}
      </tbody></table></div> : <Empty title="No leave requests" text="Your requests and decisions appear here." />}
    </Panel>
    <Panel title="My performance submissions" subtitle="Submit goals and a self-rating for a review assigned by HR.">
      {data?.performance_reviews?.length ? data.performance_reviews.map(row => <div className="list-row" key={row.id}><span>Cycle {row.cycle_id} · Rating {row.rating ?? "Not rated"}</span><Badge>{row.status}</Badge>
        {["DRAFT", "SUBMITTED"].includes(row.status) && <Button onClick={() => setReview(row)}>Edit self-review</Button>}
      </div>) : <Empty title="No assigned reviews" text="HR must create a performance review before you can submit it." />}
      {review && <SelfReview key={review.id} review={review} onClose={() => setReview(null)} onSaved={() => { setReview(null); reload(); }} />}
    </Panel>
    <Panel title="My exit requests" subtitle="Withdraw a pending resignation before HR decides it.">
      {data?.exit_cases?.length ? data.exit_cases.map(row => <div className="list-row" key={row.id}><span>Last working day: {row.last_working_day ? date(row.last_working_day) : "Not set"}</span><Badge>{row.status}</Badge>
        {["PENDING", "REQUESTED"].includes(row.status) && <Button busy={busy} onClick={() => act(async () => { await send(`/people/exit-cases/${row.id}/withdraw`); reload(); }, "Exit request withdrawn")}>Withdraw exit</Button>}
      </div>) : <Empty title="No exit requests" text="Your resignation requests and their status appear here." />}
    </Panel>
    <Panel title="My shifts and assets" subtitle="Assignments are maintained by HR and linked to your employee identity.">
      <h3>Shift assignments</h3>
      {data?.shifts?.length ? data.shifts.map(row => <div className="list-row" key={row.id}><span>{row.name} · {row.start_time} – {row.end_time}</span><span>{date(row.effective_from)} – {row.effective_to ? date(row.effective_to) : "Ongoing"}</span></div>) : <p>No shifts assigned.</p>}
      <h3>Issued assets</h3>
      {data?.assets?.length ? data.assets.map(row => <div className="list-row" key={row.id}><span>{row.asset_code} · {row.asset_type}</span><Badge>{row.status}</Badge></div>) : <p>No assets assigned.</p>}
    </Panel>
  </>;
}

function AttendanceCorrection({ record, onClose, onSaved }: { record: Attendance; onClose: () => void; onSaved: () => void }) {
  const [status, setStatus] = useState(record.status);
  const [hours, setHours] = useState(String(record.hours));
  const [reason, setReason] = useState("");
  const { act, busy } = useAction();
  return <form className="form-grid" onSubmit={event => { event.preventDefault(); void act(async () => {
    await send(`/people/attendance/${record.id}/regularize`, { requested_status: status, requested_hours: Number(hours), reason }); onSaved();
  }, "Attendance correction requested"); }}>
    <Field label="Corrected status"><select value={status} onChange={event => setStatus(event.target.value)}>{["PRESENT", "ABSENT", "LEAVE", "HOLIDAY", "HALF_DAY"].map(value => <option key={value}>{value}</option>)}</select></Field>
    <Field label="Corrected hours"><input required type="number" min="0" max="24" step="0.25" value={hours} onChange={event => setHours(event.target.value)} /></Field>
    <Field label="Correction reason"><input required minLength={2} maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></Field>
    <Button busy={busy} type="submit">Submit correction</Button><Button disabled={busy} variant="ghost" onClick={onClose}>Cancel correction</Button>
  </form>;
}

function SelfReview({ review, onClose, onSaved }: { review: Review; onClose: () => void; onSaved: () => void }) {
  const [goals, setGoals] = useState(JSON.stringify(review.goals || {}, null, 2));
  const [rating, setRating] = useState(review.rating == null ? "" : String(review.rating));
  const { act, busy } = useAction();
  return <form className="form-grid" onSubmit={event => { event.preventDefault(); void act(async () => {
    const parsed = JSON.parse(goals);
    if (!parsed || Array.isArray(parsed) || typeof parsed !== "object") throw new Error("Goals must be a JSON object");
    await send(`/people/self-service/performance/${review.id}/submit`, { goals: parsed, rating: rating ? Number(rating) : null, status: "SUBMITTED" }); onSaved();
  }, "Self-review submitted"); }}>
    <Field label="My review goals (JSON)"><textarea required rows={4} value={goals} onChange={event => setGoals(event.target.value)} /></Field>
    <Field label="My review rating"><input type="number" min="1" max="5" step="0.1" value={rating} onChange={event => setRating(event.target.value)} /></Field>
    <Button busy={busy} type="submit">Submit self-review</Button><Button disabled={busy} variant="ghost" onClick={onClose}>Cancel review</Button>
  </form>;
}
