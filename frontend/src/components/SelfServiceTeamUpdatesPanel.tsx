import { Empty, Panel, Badge, useQuery } from "../ui";

type Row = { id: string; employee_number: string; status: string; joined_at?: string; profile?: Record<string, string> };

export function SelfServiceTeamUpdatesPanel({ visible }: { visible: boolean }) {
  const reportees = useQuery<{ items: Row[] }>(visible ? "/people/self-service/team-reportees" : "");
  const joinees = useQuery<{ items: Row[] }>(visible ? "/people/self-service/new-joinees" : "");
  if (!visible) return null;
  return <div className="grid-2">
    <Panel title="My reportees" subtitle="Employees assigned to you in the local employee master.">{reportees.data?.items?.length ? reportees.data.items.map((row) => <div className="list-row" key={row.id}><span><strong>{row.employee_number}</strong><small>{row.profile?.designation || "Employee"}</small></span><Badge>{row.status}</Badge></div>) : <Empty title="No reportees" text="No direct reportees are assigned to your profile." />}</Panel>
    <Panel title="New joinees" subtitle="Recently joined employees in your local organization.">{joinees.data?.items?.length ? joinees.data.items.map((row) => <div className="list-row" key={row.id}><span><strong>{row.employee_number}</strong><small>{new Date(row.joined_at || "").toLocaleDateString()}</small></span><Badge>{row.status}</Badge></div>) : <Empty title="No new joinees" text="No joined employees are available yet." />}</Panel>
  </div>;
}
