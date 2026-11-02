import { Badge, Button, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function SelfServiceDocumentCatalogPanel({ visible }: { visible: boolean }) {
  const documents = useQuery<{ items: Row[]; categories: string[]; years: (string | number)[] }>(visible ? "/people/self-service/documents/catalog" : "");
  if (!visible) return null;
  return <Panel title="My document catalog" subtitle="Download your local employment documents by category and year.">
    {documents.data?.items.length ? <><div className="list-row"><span>Categories: {documents.data.categories.join(", ") || "None"}</span><Badge>{documents.data.years.join(", ") || "No years"}</Badge></div><div className="table-wrap"><table><thead><tr><th>Document</th><th>Category</th><th>Year</th><th>Status</th><th /></tr></thead><tbody>{documents.data.items.map((row) => <tr key={row.id}><td>{row.file_name}</td><td>{row.category}</td><td>{row.year || "—"}</td><td><Badge>{row.status}</Badge></td><td><Button variant="ghost" onClick={() => window.open(`/api/people/self-service/documents/${row.id}/download`, "_blank")}>Download</Button></td></tr>)}</tbody></table></div></> : <Empty title="No employee documents" text="Documents released by HR will appear here." />}
  </Panel>;
}
