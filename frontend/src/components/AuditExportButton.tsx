import { Button } from "../ui";

export function AuditExportButton() {
  return <Button variant="secondary" onClick={() => { window.location.assign("/api/people/audit/export"); }}>Export audit CSV</Button>;
}
