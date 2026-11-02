import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction, useQuery } from "../ui";

export function CompanyDetailsPanel({ visible }: { visible: boolean }) {
  const query = useQuery<any>(visible ? "/hr/company/details" : "");
  const { act } = useAction();
  const [form, setForm] = useState<any>(null);
  const value = form || query.data || {};
  if (!visible) return null;
  const set = (key: string, next: string) => setForm({ ...(form || query.data || {}), [key]: next });
  return <Panel title="Company details" subtitle="Maintain local company identity and contact details used by HR workflows."><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/hr/company/details", { name: value.name, industry: value.industry, location: value.location, contact_email: value.contact_email, contact_phone: value.contact_phone, website: value.website || null, metadata: value.metadata || {} }, "PUT"); setForm(null); query.reload(); }, "Company details saved"); }}><input required aria-label="Company name" placeholder="Company name" value={value.name || ""} onChange={(e) => set("name", e.target.value)} /><input aria-label="Industry" placeholder="Industry" value={value.industry || ""} onChange={(e) => set("industry", e.target.value)} /><input aria-label="Location" placeholder="Location" value={value.location || ""} onChange={(e) => set("location", e.target.value)} /><input type="email" aria-label="Company email" placeholder="Contact email" value={value.contact_email || ""} onChange={(e) => set("contact_email", e.target.value)} /><input aria-label="Company phone" placeholder="Contact phone" value={value.contact_phone || ""} onChange={(e) => set("contact_phone", e.target.value)} /><input aria-label="Company website" placeholder="Website" value={value.website || ""} onChange={(e) => set("website", e.target.value)} /><Button type="submit">Save company details</Button></form></Panel>;
}
