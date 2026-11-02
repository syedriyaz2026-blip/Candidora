import { useEffect, useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
const sections = ["bank", "education", "passport", "personal", "family", "address", "language", "nomination"];
export function EmployeeProfileCardsPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const [employeeId, setEmployeeId] = useState("");
  const [section, setSection] = useState("personal");
  const [raw, setRaw] = useState("{}");
  const detail = useQuery<{ data: Record<string, unknown> }>(visible && employeeId ? `/people/employees/${employeeId}/profile-sections/${section}` : "");
  const { act } = useAction();
  useEffect(() => { if (detail.data?.data) setRaw(JSON.stringify(detail.data.data)); }, [detail.data]);
  if (!visible) return null;
  return <Panel title="Employee profile cards" subtitle="Maintain bank, education, passport, personal, family, address, language, and nomination details."><div className="inline-actions"><select aria-label="Profile card employee" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}><option value="">Select employee</option>{employees.map((x) => <option key={x.id} value={x.id}>{x.employee_number}</option>)}</select><select aria-label="Profile card section" value={section} onChange={(e) => { setSection(e.target.value); setRaw("{}"); }} >{sections.map((item) => <option key={item} value={item}>{item}</option>)}</select></div>{employeeId && <><div className="list-row"><span>Current {section} details</span><Badge>{detail.data ? "LOADED" : "EMPTY"}</Badge></div><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/people/employees/${employeeId}/profile-sections/${section}`, JSON.parse(raw), "PUT"); detail.reload(); }, `${section} details saved`); }}><input aria-label={`${section} details JSON`} placeholder='Details JSON: {"field":"value"}' value={raw} onChange={(e) => setRaw(e.target.value)} /><Button type="submit">Save details</Button><Button type="button" variant="ghost" onClick={() => act(async () => { await send(`/people/employees/${employeeId}/profile-sections/${section}`, {}, "DELETE"); setRaw("{}"); detail.reload(); }, `${section} details deleted`)}>Delete details</Button></form>{detail.data?.data && <pre className="muted">{JSON.stringify(detail.data.data, null, 2)}</pre>}</>}{!employees.length && <Empty title="No employees" text="Create an employee before editing profile cards." />}</Panel>;
}
