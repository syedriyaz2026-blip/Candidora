import { Badge, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function SelfServiceSettlement({ visible }: { visible: boolean }) {
  const self = useQuery<{ exit_cases: Row[] }>(visible ? "/people/self-service" : "");
  if (!visible) return null;
  const cases = self.data?.exit_cases || [];
  return <Panel title="Exit & final settlement" subtitle="Settlement details become visible after HR calculates the final amount.">{cases.length ? cases.map((row) => <div className="list-row" key={row.id}><span>{row.status}{row.settlement ? ` · Net ${row.settlement.net}` : " · Settlement pending"}</span><Badge>{row.status}</Badge></div>) : <Empty title="No exit case" text="There is no exit case linked to your employee profile." />}</Panel>;
}
