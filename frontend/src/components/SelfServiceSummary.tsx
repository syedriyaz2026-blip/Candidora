import { Badge, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

type SelfService = {
  documents: Row[];
  salary: Row[];
  performance_reviews: Row[];
  exit_cases: Row[];
  payroll_entries: Row[];
};

export function SelfServiceSummary({ visible }: { visible: boolean }) {
  const self = useQuery<SelfService>(visible ? "/people/self-service" : "");
  if (!visible) return null;
  const data = self.data;
  return <><Panel title="My documents & compliance" subtitle="Your employment documents and verification status are visible here; HR controls verification.">{data?.documents?.length ? <div className="table-wrap"><table><thead><tr><th>Document</th><th>Status</th><th>Expires</th></tr></thead><tbody>{data.documents.map((row) => <tr key={row.id}><td>{row.document_type}</td><td><Badge>{row.status}</Badge></td><td>{row.expires_at ? new Date(row.expires_at).toLocaleDateString() : "No expiry"}</td></tr>)}</tbody></table></div> : <Empty title="No documents" text="Employment documents will appear when HR adds them." />}</Panel><Panel title="My salary" subtitle="Your current effective salary structure is read-only in self-service.">{data?.salary?.length ? <div className="table-wrap"><table><thead><tr><th>Effective from</th><th>Currency</th><th>Components</th></tr></thead><tbody>{data.salary.map((row) => <tr key={row.id}><td>{new Date(row.effective_from).toLocaleDateString()}</td><td>{row.currency}</td><td>{Object.entries(row.components || {}).map(([key, value]) => `${key}: ${value}`).join(" · ")}</td></tr>)}</tbody></table></div> : <Empty title="No salary structure" text="Your salary structure has not been configured yet." />}</Panel><Panel title="My payslips" subtitle="Payroll history is read-only and available after each payroll run is calculated.">{data?.payroll_entries?.length ? <div className="table-wrap"><table><thead><tr><th>Payroll entry</th><th>Gross</th><th>Net</th><th>Status</th></tr></thead><tbody>{data.payroll_entries.map((row) => <tr key={row.id}><td>{row.id}</td><td>{row.gross}</td><td>{row.net}</td><td><Badge>{row.status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No payslips" text="Payroll entries will appear after payroll is processed." />}</Panel><Panel title="My performance" subtitle="Review outcomes and ratings recorded by authorized reviewers.">{data?.performance_reviews?.length ? <div className="table-wrap"><table><thead><tr><th>Cycle</th><th>Rating</th><th>Status</th></tr></thead><tbody>{data.performance_reviews.map((row) => <tr key={row.id}><td>{row.cycle_id}</td><td>{row.rating ?? "—"}</td><td><Badge>{row.status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No performance reviews" text="Performance reviews will appear after a review cycle is created." />}</Panel><Panel title="My exit status" subtitle="Exit requests and final settlement status remain visible to the employee.">{data?.exit_cases?.length ? data.exit_cases.map((row) => <div className="list-row" key={row.id}><span>{row.status} · Last working day: {row.last_working_day ? new Date(row.last_working_day).toLocaleDateString() : "Not set"}</span><Badge>{row.status}</Badge></div>) : <Empty title="No exit case" text="There is no active exit request for your employee profile." />}</Panel></>;
}
