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

export async function fileToBase64(file: Blob) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  const chunkSize = 32_768;
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
  }
  return btoa(binary);
}
