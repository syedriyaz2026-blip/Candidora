import { useState } from "react";
import { Button, Empty, LoadState, Panel, useAction, useQuery } from "../ui";
import { send } from "../api";

type Report = { id: string; name: string; path: string; supports_date_range: boolean };

export function ReportCatalogPanel({ visible }: { visible: boolean }) {
  const reports = useQuery<{ items: Report[] }>(visible ? "/people/reports/catalog" : "");
  const [selected, setSelected] = useState<Report | null>(null);
  const [formatName, setFormatName] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const { act } = useAction();
  const query = selected && selected.supports_date_range && (fromDate || toDate) ? `?${fromDate ? `from_date=${fromDate}` : ""}${fromDate && toDate ? "&" : ""}${toDate ? `to_date=${toDate}` : ""}` : "";
  const data = useQuery<Record<string, unknown>>(visible && selected ? `${selected.path}${query}` : "");
  if (!visible) return null;
  return <Panel title="Report gallery" subtitle="Available organization-scoped HR reports in the local application.">
    {reports.data?.items?.length ? <>
      <div className="table-wrap"><table><thead><tr><th>Report</th><th>Endpoint</th><th>Date range</th><th /></tr></thead><tbody>{reports.data.items.map((report) => <tr key={report.id}><td>{report.name}</td><td>{report.path}</td><td>{report.supports_date_range ? "Supported" : "Not required"}</td><td><Button variant="secondary" onClick={() => setSelected(report)}>{selected?.id === report.id ? "Selected" : "Run report"}</Button></td></tr>)}</tbody></table></div>
      {selected && <div className="panel nested-panel"><div className="panel-heading"><div><h3>{selected.name}</h3><p>{selected.path}</p></div><div className="inline-actions"><a className="button ghost" href={`/api/people/reports/data/${selected.id}/export${query}`}>Export CSV</a><Button variant="secondary" onClick={() => setSelected(null)}>Close</Button></div></div>{selected.supports_date_range && <div className="inline-actions"><label>From <input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} /></label><label>To <input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} /></label></div>}<LoadState loading={data.loading} error={data.error}><pre className="code-block">{data.data ? JSON.stringify(data.data, null, 2) : ""}</pre></LoadState><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { const result = await send<{ columns: string[] }>("/people/reports/columns", { report_id: selected.id }); await send("/people/reports/formats", { report_id: selected.id, name: formatName, columns: result.columns }); setFormatName(""); }, "Report format saved"); }}><input required aria-label="Report format name" placeholder="Save format name" value={formatName} onChange={(e) => setFormatName(e.target.value)} /><Button type="submit">Save format</Button></form></div>}
    </> : <Empty title="No reports available" text="Report definitions will appear here when configured." />}
  </Panel>;
}
