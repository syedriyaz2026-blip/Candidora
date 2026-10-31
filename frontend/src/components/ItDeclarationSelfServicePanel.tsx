import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";

export function ItDeclarationSelfServicePanel({ visible }: { visible: boolean }) {
  const [form, setForm] = useState({ financial_year: "2026-27", tax_regime: "OLD", components: '{"hra": 0, "section_80c": 0, "section_24": 0}' });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="IT declaration" subtitle="Submit your HRA, investment, and Section 24 declaration for HR review.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let components: Record<string, number>; try { components = JSON.parse(form.components); } catch { throw new Error("Declaration components must be valid JSON"); } await send("/people/self-service/it-declarations", { financial_year: form.financial_year, tax_regime: form.tax_regime, components }); }, "IT declaration submitted"); }}>
      <input required aria-label="Financial year" placeholder="Financial year" value={form.financial_year} onChange={(event) => setForm({ ...form, financial_year: event.target.value })} />
      <select aria-label="Tax regime" value={form.tax_regime} onChange={(event) => setForm({ ...form, tax_regime: event.target.value })}><option value="OLD">Old regime</option><option value="NEW">New regime</option></select>
      <input required aria-label="Declaration components" placeholder='Components JSON' value={form.components} onChange={(event) => setForm({ ...form, components: event.target.value })} />
      <Button type="submit">Submit declaration</Button>
    </form>
  </Panel>;
}
