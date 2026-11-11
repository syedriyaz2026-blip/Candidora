import { useState } from "react";
import { api } from "../api";
import { Button, Panel, useAction } from "../ui";

type Result = { exempt_hra: number; taxable_hra: number; annual_basic: number; annual_hra: number; annual_rent: number };
type TaxResult = { taxable_income: number; estimated_tax: number; local_only: boolean };

export function ItCalculatorPanel({ visible }: { visible: boolean }) {
  const [form, setForm] = useState({ basic_salary_monthly: "50000", hra_received_monthly: "20000", rent_paid_monthly: "15000", city_type: "NON_METRO", months: "12" });
  const [result, setResult] = useState<Result | null>(null);
  const [taxResult, setTaxResult] = useState<TaxResult | null>(null);
  const [taxForm, setTaxForm] = useState({ annual_income: "1200000", deductions: "150000" });
  const [slabs, setSlabs] = useState("");
  const [error, setError] = useState("");
  const [componentItems, setComponentItems] = useState<{ description: string; tooltip: string; category: string; amount: string }[]>([]);
  const { act } = useAction();
  if (!visible) return null;
  const update = (key: string, value: string) => setForm((current) => ({ ...current, [key]: value }));
  return <Panel title="Income-tax HRA calculator" subtitle="Calculate HRA and load local IT declaration components for the employee self-service workflow.">
    <form className="inline-actions" onSubmit={async (event) => { event.preventDefault(); setError(""); try { const value = await api<Result>("/statutory/it/hra-calculate", { method: "POST", body: JSON.stringify({ basic_salary_monthly: Number(form.basic_salary_monthly), hra_received_monthly: Number(form.hra_received_monthly), rent_paid_monthly: Number(form.rent_paid_monthly), city_type: form.city_type, months: Number(form.months) }) }); setResult(value); } catch (e) { setError(e instanceof Error ? e.message : "Calculation failed"); } }}>
      <input aria-label="Monthly basic salary" type="number" min="0" value={form.basic_salary_monthly} onChange={(e) => update("basic_salary_monthly", e.target.value)} />
      <input aria-label="Monthly HRA" type="number" min="0" value={form.hra_received_monthly} onChange={(e) => update("hra_received_monthly", e.target.value)} />
      <input aria-label="Monthly rent" type="number" min="0" value={form.rent_paid_monthly} onChange={(e) => update("rent_paid_monthly", e.target.value)} />
      <select aria-label="City type" value={form.city_type} onChange={(e) => update("city_type", e.target.value)}><option value="METRO">Metro</option><option value="NON_METRO">Non-metro</option></select>
      <input aria-label="Months" type="number" min="1" max="12" value={form.months} onChange={(e) => update("months", e.target.value)} />
      <Button type="submit">Calculate</Button>
    </form>
    {error && <p className="error">{error}</p>}
    {result && <div className="list-row"><span>Exempt HRA: <strong>{result.exempt_hra.toFixed(2)}</strong></span><span>Taxable HRA: <strong>{result.taxable_hra.toFixed(2)}</strong></span></div>}
    <form className="inline-actions" onSubmit={async (event) => { event.preventDefault(); setError(""); setTaxResult(null); try { const value = await api<TaxResult>("/statutory/it/income-tax-calculate", { method: "POST", body: JSON.stringify({ annual_income: Number(taxForm.annual_income), deductions: Number(taxForm.deductions), ...(slabs.trim() ? { slabs: JSON.parse(slabs) } : {}) }) }); setTaxResult(value); } catch (e) { setError(e instanceof Error ? e.message : "Tax calculation failed"); } }}>
      <input aria-label="Annual income" type="number" min="0" value={taxForm.annual_income} onChange={(e) => setTaxForm({ ...taxForm, annual_income: e.target.value })} />
      <input aria-label="Annual deductions" type="number" min="0" value={taxForm.deductions} onChange={(e) => setTaxForm({ ...taxForm, deductions: e.target.value })} />
      <Button type="submit">Estimate annual tax</Button>
      <label>Custom tax slabs<textarea aria-label="Custom tax slabs JSON" placeholder='[{"upto":500000,"rate":0},{"upto":null,"rate":0.1}]' value={slabs} onChange={(event) => setSlabs(event.target.value)} /></label>
    </form>
    <p>This is a local slab estimate. Supply the applicable approved slabs, or leave blank to use the existing application defaults. It does not include a verified tax filing or automatically update payroll withholding.</p>
    {taxResult && <div className="list-row"><span>Taxable income: <strong>{taxResult.taxable_income.toFixed(2)}</strong></span><span>Estimated tax: <strong>{taxResult.estimated_tax.toFixed(2)}</strong></span></div>}
    <div className="list-row"><span><strong>IT components</strong></span><Button variant="ghost" onClick={() => act(async () => { const value = await api<{ items: typeof componentItems }>("/statutory/it/components", { method: "POST", body: JSON.stringify([]) }); setComponentItems(value.items); }, "IT components loaded")}>Load components</Button></div>
    {componentItems.map((row) => <div className="list-row" key={row.category}><span>{row.description}</span><small>{row.tooltip || "Configured local component"}</small></div>)}
  </Panel>;
}
