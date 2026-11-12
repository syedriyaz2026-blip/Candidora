import { Badge, Button, Empty, Panel, useQuery } from "../ui";
export function StatutoryDashboardPanel({ visible }: { visible: boolean }) {
  const dashboard = useQuery<Record<string, any>>(visible ? "/statutory/dashboard" : "");
  const calendar = useQuery<{ year: number; holidays: any[]; pf_periods: any[] }>(visible ? "/statutory/calendar" : "");
  const published = useQuery<{ items: any[] }>(visible ? "/statutory/published-items" : "");
  const todo = useQuery<{ items: any[] }>(visible ? "/statutory/todo" : "");
  if (!visible) return null;
  const pendingPf = (todo.data?.items || []).filter((item) => item.type === "PF_BATCH");
  return <Panel title="Statutory compliance dashboard" subtitle="Organization-scoped readiness across configuration, documents, holidays, and PF processing. Local preparation does not verify government filing or payment."
    action={<Button variant="ghost" onClick={() => { dashboard.reload(); calendar.reload(); published.reload(); todo.reload(); }}>Refresh statutory status</Button>}>
    {dashboard.data ? <div className="metric-grid">
      {Object.entries(dashboard.data).filter(([, value]) => typeof value !== "object").map(([key, value]) => <div className="metric-card" key={key}><span>{key.replaceAll("_", " ")}</span><strong>{String(value)}</strong><small>Local compliance records</small></div>)}
      <div className="list-row"><span>Configuration types</span><Badge>{Object.entries(dashboard.data.by_type || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "None"}</Badge></div>
      <div className="list-row"><span>PF batch status</span><Badge>{Object.entries(dashboard.data.pf_batch_status || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "None"}</Badge></div>
      {calendar.data && <><div className="list-row"><span>{calendar.data.year} holidays</span><Badge>{calendar.data.holidays.length}</Badge></div><div className="list-row"><span>PF periods</span><Badge>{calendar.data.pf_periods.length}</Badge></div></>}
      <div className="list-row"><span>Published compliance items</span><Badge>{published.data?.items?.length ?? 0}</Badge></div>
      <div className="list-row"><span>Pending statutory to-do items</span><Badge>{todo.data ? todo.data.items.length : "Unavailable"}</Badge></div>
    </div> : <Empty title="No statutory dashboard data" text="Compliance metrics will appear after local configuration is created." />}
    {todo.error && <p role="alert">Pending statutory status could not be loaded: {todo.error}</p>}
    {pendingPf.length > 0 && <section aria-label="PF filing evidence pending">
      <h3>PF filing evidence pending</h3>
      <p>These batches remain pending. Local working, challan files and portal readiness do not confirm filing or payment.</p>
      {pendingPf.map((item) => <div className="list-row" key={item.id}><span>{item.title}</span><Badge>{item.status}</Badge><span>Government filing: not verified · Payment: not verified</span></div>)}
    </section>}
  </Panel>;
}
