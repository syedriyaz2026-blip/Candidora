import { Empty, Panel, useQuery } from "../ui";

type Team = { items: { id: string; employee_number: string; status: string; employment_type: string; joined_at?: string }[] };

export function SelfServiceTeamOverviewPanel({ visible }: { visible: boolean }) {
  const team = useQuery<Team>(visible ? "/people/self-service/team-overview" : "");
  if (!visible) return null;
  return <Panel title="Team overview" subtitle="Direct reports connected to your local employee profile.">{team.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Status</th><th>Employment</th><th>Joined</th></tr></thead><tbody>{team.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{row.status}</td><td>{row.employment_type}</td><td>{row.joined_at ? new Date(row.joined_at).toLocaleDateString() : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No direct reports" text="Employees reporting to you will appear here." />}</Panel>;
}
