import type { Row } from "../api";
import { Badge, Empty, LoadState, Panel, useQuery } from "../ui";

function label(value: unknown) {
  return String(value || "—").replaceAll("_", " ");
}

export function RelationshipLedgerPanel({
  title = "Relationship ledger",
  subtitle = "Audited cross-module relationships are scoped to your organization, agency, or candidate account.",
}: {
  title?: string;
  subtitle?: string;
}) {
  const relationships = useQuery<{ items: Row[]; total: number }>("/relationships?status=ACTIVE");
  return (
    <Panel title={title} subtitle={subtitle}>
      <LoadState loading={relationships.loading} error={relationships.error} retry={relationships.reload}>
        {relationships.data?.items?.length ? (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Subject</th><th>Relationship</th><th>Target</th><th>Scope</th><th>Status</th></tr></thead>
              <tbody>
                {relationships.data.items.map((row) => (
                  <tr key={row.id}>
                    <td>{label(row.subject_type)}<small>{row.subject_id}</small></td>
                    <td><strong>{label(row.relationship_type)}</strong><small>{row.source_type}</small></td>
                    <td>{label(row.target_type)}<small>{row.target_id}</small></td>
                    <td>{row.scope_type ? `${label(row.scope_type)} · ${row.scope_id}` : "Global"}</td>
                    <td><Badge>{row.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No active relationships" text="Approved submissions, assignments, interviews, and placements will appear here as relationship edges are recorded." />
        )}
      </LoadState>
    </Panel>
  );
}
