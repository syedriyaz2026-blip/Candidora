import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeeBenefitsPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const [form, setForm] = useState({ employee_id: "", insurance_provider: "", insurance_policy_number: "", insurance_sum_insured: "", family_members: "[]" });
  const { act } = useAction();
  const benefits = useQuery<{ benefits: Row }>(visible && form.employee_id ? `/people/employees/${form.employee_id}/benefits` : "");
  const insurance = useQuery<{ insurance: Row }>(visible && form.employee_id ? `/people/employees/${form.employee_id}/insurance` : "");
  if (!visible) return null;
  return <Panel title="Benefits and family" subtitle="Maintain employee insurance coverage and family-member details.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let family_members: unknown; try { family_members = JSON.parse(form.family_members); } catch { throw new Error("Family members must be valid JSON"); } if (!Array.isArray(family_members)) throw new Error("Family members must be a JSON array"); await send(`/people/employees/${form.employee_id}/benefits`, { insurance_provider: form.insurance_provider, insurance_policy_number: form.insurance_policy_number, insurance_sum_insured: Number(form.insurance_sum_insured || 0), family_members }, "PUT"); setForm({ employee_id: form.employee_id, insurance_provider: "", insurance_policy_number: "", insurance_sum_insured: "", family_members: "[]" }); benefits.reload(); }, "Benefits saved"); }}>
      <select required aria-label="Benefits employee" value={form.employee_id} onChange={(event) => setForm({ ...form, employee_id: event.target.value })}><option value="">Select employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.employee_number}</option>)}</select>
      <input aria-label="Insurance provider" placeholder="Insurance provider" value={form.insurance_provider} onChange={(event) => setForm({ ...form, insurance_provider: event.target.value })} />
      <input aria-label="Insurance policy number" placeholder="Policy number" value={form.insurance_policy_number} onChange={(event) => setForm({ ...form, insurance_policy_number: event.target.value })} />
      <input type="number" min="0" aria-label="Insurance sum insured" placeholder="Sum insured" value={form.insurance_sum_insured} onChange={(event) => setForm({ ...form, insurance_sum_insured: event.target.value })} />
      <input aria-label="Family members JSON" placeholder='Family JSON: [{"name":"...","relationship":"..."}]' value={form.family_members} onChange={(event) => setForm({ ...form, family_members: event.target.value })} />
      <Button type="submit">Save benefits</Button>
    </form>
    {benefits.data?.benefits && <div className="list-row"><span><strong>{employees.find((employee) => employee.id === form.employee_id)?.employee_number || "Employee"}</strong><br />{benefits.data.benefits.insurance_provider || "No insurance provider"} · {benefits.data.benefits.insurance_policy_number || "No policy number"} · Sum insured: {benefits.data.benefits.insurance_sum_insured || 0}</span><span className="inline-actions">Family members: {Array.isArray(benefits.data.benefits.family_members) ? benefits.data.benefits.family_members.length : 0}<Badge>{insurance.data?.insurance?.final_status || "DRAFT"}</Badge>{insurance.data?.insurance?.final_status !== "FINAL" && <Button variant="secondary" onClick={() => act(async () => { await send(`/people/employees/${form.employee_id}/insurance/finalize`, {}, "POST"); insurance.reload(); }, "Insurance finalized")}>Finalize insurance</Button>}</span></div>}
  </Panel>;
}
