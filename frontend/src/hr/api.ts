import { send } from "../api";

export const hrPayrollPaths = {
  runs: "/people/payroll/runs",
  entries: (runId: string) => `/people/payroll/runs/${runId}/entries`,
  export: (runId: string) => `/api/people/payroll/runs/${runId}/export`,
};

export const hrPayrollApi = {
  calculate: (runId: string) => send(`/people/payroll/runs/${runId}/calculate`),
  decide: (runId: string, decision: "APPROVED" | "REJECTED" | "PAID", note: string) =>
    send(`/people/payroll/runs/${runId}/decision`, { decision, note }),
};
