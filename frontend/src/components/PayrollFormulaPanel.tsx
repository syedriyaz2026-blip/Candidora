import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";

export function PayrollFormulaPanel({ visible }: { visible: boolean }) {
  const [formula, setFormula] = useState("basic + hra * 0.5");
  const [values, setValues] = useState('{"basic": 0, "hra": 0}');
  const [result, setResult] = useState<number | null>(null);
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Payroll formula evaluator" subtitle="Evaluate safe arithmetic formulas against local payroll component values.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { const output = await send<{ value: number }>("/people/payroll/formula/evaluate", { formula, values: JSON.parse(values) }); setResult(output.value); }, "Formula evaluated"); }}>
      <input aria-label="Payroll formula" value={formula} onChange={(event) => setFormula(event.target.value)} />
      <input aria-label="Payroll formula values" value={values} onChange={(event) => setValues(event.target.value)} />
      <Button type="submit">Evaluate</Button>
      {result !== null && <strong>Result: {result}</strong>}
    </form>
  </Panel>;
}
