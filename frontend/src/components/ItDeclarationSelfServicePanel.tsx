import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Declaration = { id: string; financial_year: string; tax_regime: string; total_declared: number; status: string };

export function ItDeclarationSelfServicePanel({ visible }: { visible: boolean }) {
  const declarations = useQuery<{ items: Declaration[] }>(visible ? "/people/self-service/it-declarations" : "");
  const [form, setForm] = useState({ financial_year: "2026-27", tax_regime: "OLD", components: '{"hra": 0, "section_80c": 0, "section_24": 0}' });
  const [proof, setProof] = useState({ declaration_id: "", component: "", file: null as File | null, vouched_amount: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="IT declaration" subtitle="Submit, download, or request a local notification for your tax declaration.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let components: Record<string, number>; try { components = JSON.parse(form.components); } catch { throw new Error("Declaration components must be valid JSON"); } await send("/people/self-service/it-declarations", { financial_year: form.financial_year, tax_regime: form.tax_regime, components }); declarations.reload(); }, "IT declaration submitted"); }}>
      <input required aria-label="Financial year" placeholder="Financial year" value={form.financial_year} onChange={(event) => setForm({ ...form, financial_year: event.target.value })} />
      <select aria-label="Tax regime" value={form.tax_regime} onChange={(event) => setForm({ ...form, tax_regime: event.target.value })}><option value="OLD">Old regime</option><option value="NEW">New regime</option></select>
      <input required aria-label="Declaration components" placeholder="Components JSON" value={form.components} onChange={(event) => setForm({ ...form, components: event.target.value })} />
      <Button type="submit">Submit declaration</Button>
    </form>
    {declarations.data?.items?.length ? declarations.data.items.map((row) => <div className="list-row" key={row.id}><span><strong>{row.financial_year}</strong><small>{row.tax_regime} · Declared {row.total_declared}</small></span><Badge>{row.status}</Badge><div className="inline-actions"><a className="button ghost" href={`/api/people/self-service/it-declarations/${row.id}/download`}>Download CSV</a><Button variant="ghost" onClick={() => act(async () => { await send(`/people/self-service/it-declarations/${row.id}/mail`, undefined, "POST"); }, "Local export notification queued")}>Notify me</Button>{["SUBMITTED", "APPROVED"].includes(row.status) && <Button variant="secondary" onClick={() => setProof({ ...proof, declaration_id: row.id })}>Upload proof</Button>}</div>{proof.declaration_id === row.id && <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); if (!proof.file) return; void act(async () => { const content_base64 = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(",")[1] || ""); reader.onerror = () => reject(new Error("Unable to read proof file")); reader.readAsDataURL(proof.file as File); }); await send("/people/self-service/it-declarations/proofs", { declaration_id: row.id, component: proof.component, file_name: proof.file?.name, content_base64, vouched_amount: proof.vouched_amount ? Number(proof.vouched_amount) : 0 }); setProof({ declaration_id: "", component: "", file: null, vouched_amount: "" }); }, "Proof uploaded"); }}><input required aria-label="Proof component" placeholder="Component e.g. section_80c" value={proof.component} onChange={(event) => setProof({ ...proof, component: event.target.value })} /><input required type="file" onChange={(event) => setProof({ ...proof, file: event.target.files?.[0] || null })} /><input type="number" min="0" step="0.01" aria-label="Vouched amount" placeholder="Vouched amount" value={proof.vouched_amount} onChange={(event) => setProof({ ...proof, vouched_amount: event.target.value })} /><Button type="submit">Submit proof</Button></form>}</div>) : <Empty title="No declarations" text="Submit a declaration for the current financial year." />}
  </Panel>;
}
