import { useState } from "react";
import { Button, Empty, LoadState, Panel, useQuery } from "../ui";

type Report = { id: string; name: string; path: string; supports_date_range: boolean };

export function ReportCatalogPanel({ visible }: { visible: boolean }) {
  const reports = useQuery<{ items: Report[] }>(visible ? "/people/reports/catalog" : "");
  const [selected, setSelected] = useState<Report | null>(null);
  const data = useQuery<Record<string, unknown>>(visible && selected ? selected.path : "");
  if (!visible) return null;
  return <Panel title="Report gallery" subtitle="Available organization-scoped HR reports in the local application.">
    {reports.data?.items?.length ? <>
      <div className="table-wrap"><table><thead><tr><th>Report</th><th>Endpoint</th><th>Date range</th><th /></tr></thead><tbody>{reports.data.items.map((report) => <tr key={report.id}><td>{report.name}</td><td>{report.path}</td><td>{report.supports_date_range ? "Supported" : "Not required"}</td><td><Button variant="secondary" onClick={() => setSelected(report)}>{selected?.id === report.id ? "Selected" : "Run report"}</Button></td></tr>)}</tbody></table></div>
      {selected && <div className="panel nested-panel"><div className="panel-heading"><div><h3>{selected.name}</h3><p>{selected.path}</p></div><Button variant="secondary" onClick={() => setSelected(null)}>Close</Button></div><LoadState loading={data.loading} error={data.error}><pre className="code-block">{data.data ? JSON.stringify(data.data, null, 2) : ""}</pre></LoadState></div>}
    </> : <Empty title="No reports available" text="Report definitions will appear here when configured." />}
  </Panel>;
}
