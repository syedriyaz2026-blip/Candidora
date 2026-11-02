import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function OrganizationMembers({ visible }: { visible: boolean }) {
  const members = useQuery<{ items: Row[] }>(visible ? "/hr/members" : "");
  const [roles, setRoles] = useState<Record<string, string>>({});
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Organization access" subtitle="Assign or revoke safe organization roles without exposing global administrator permissions.">
    {members.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Member</th><th>Email</th><th>Status</th><th>Current role</th><th>Effective permissions</th><th>Access controls</th></tr></thead><tbody>{members.data.items.map((member) => <tr key={member.id}><td>{member.name || "Unnamed"}</td><td>{member.email}</td><td><Badge>{member.active ? "ACTIVE" : "INACTIVE"}</Badge></td><td>{member.primary_role || "—"}</td><td><span title={Array.isArray(member.permissions) ? member.permissions.join(", ") : "No permissions"}><Badge>{Array.isArray(member.permissions) ? member.permissions.length : 0}</Badge></span></td><td><div className="inline-actions"><select aria-label={`Role for ${member.email}`} value={roles[member.id] || "employee"} onChange={(event) => setRoles({ ...roles, [member.id]: event.target.value })}><option value="employee">Employee</option><option value="manager">Manager</option><option value="hr_admin">HR administrator</option><option value="company_user">Company user</option></select><Button disabled={!member.active} onClick={() => act(async () => { await send(`/hr/members/${member.id}/role`, { role: roles[member.id] || "employee", is_primary: true }); members.reload(); }, "Organization role assigned")}>Assign</Button>{member.primary_role && ["employee", "manager", "hr_admin", "company_user"].includes(member.primary_role) ? <Button variant="ghost" onClick={() => act(async () => { await send(`/hr/members/${member.id}/role/${member.primary_role}`, undefined, "DELETE"); members.reload(); }, "Organization role revoked")}>Revoke</Button> : null}</div></td></tr>)}</tbody></table></div> : <Empty title="No organization members" text="Verified organization users will appear here for access management." />}
  </Panel>;
}
