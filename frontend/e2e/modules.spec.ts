import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

test("CRM, account details, billing and catalogue connect through the browser", async ({ page }, testInfo) => {
  test.skip(process.env.APP_ENV !== "testing" || !process.env.DATABASE_URL?.includes(".runtime"), "Requires scripts/run-e2e-isolated.ps1");
  test.setTimeout(180000);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  const email = `module-browser-${Date.now()}@example.com`;
  const registered = await page.request.post("/api/auth/register", { data: { name: "Module Browser Operator", email, password: "Module-Browser-Only-82367!", account_type: "candidate" } });
  expect(registered.status(), await registered.text()).toBe(201);
  const session = await registered.json();
  const root = path.resolve(process.cwd(), "..");
  execFileSync(path.join(root, ".venv", "Scripts", "python.exe"), [path.join(root, "scripts", "e2e_module_fixture.py"), email], { cwd: root, env: process.env, timeout: 60000 });
  const lead = await page.request.post("/api/public/marketing-leads", { data: { name: "Browser lead", email: `lead-${Date.now()}@example.com`, lead_type: "COMPANY", company_name: "Browser prospect", consent: true } });
  expect(lead.status(), await lead.text()).toBe(201);
  const leadId = (await lead.json()).id;

  await page.goto("/admin/leads");
  await page.getByLabel("Search leads").fill("Browser prospect");
  await page.getByRole("button", { name: "Open enquiry" }).click();
  await page.getByLabel("Pipeline status").selectOption("QUALIFIED");
  await page.getByRole("button", { name: "Assign to me" }).click();
  await page.getByLabel("Follow-up time").fill("2027-01-12T14:30");
  await page.getByLabel("Update note").fill("Browser-tested customer discovery");
  await page.getByRole("button", { name: "Save lead" }).click();
  await expect.poll(async () => (await (await page.request.get(`/api/admin/leads/${leadId}`)).json()).status).toBe("QUALIFIED");
  await page.getByLabel("Activity type").selectOption("CALL");
  await page.getByLabel("Activity details").fill("Discussed recruitment and payroll requirements");
  await page.getByRole("button", { name: "Record activity" }).click();
  await expect(page.getByText("Discussed recruitment and payroll requirements", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("crm-desktop.png"), fullPage: true });

  await page.goto(`/admin/users/${session.user.id}`);
  await expect(page.getByRole("heading", { name: "User account", exact: true })).toBeVisible();
  await page.getByLabel("Name", { exact: true }).fill("Module Browser Verified");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect.poll(async () => (await (await page.request.get(`/api/admin/users/${session.user.id}`)).json()).name).toBe("Module Browser Verified");

  await page.goto("/billing");
  await expect(page.getByRole("heading", { name: "Manage your plan and billing." })).toBeVisible();
  await page.getByRole("button", { name: "Start Free", exact: true }).first().click();
  await expect.poll(async () => (await (await page.request.get("/api/billing/subscription")).json()).has_subscription).toBe(true);
  await expect(page.getByRole("heading", { name: "Invoices", exact: true })).toBeVisible();

  await page.goto("/service-catalog");
  await page.getByLabel("Module", { exact: true }).selectOption("M24");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  const service = page.locator('h3 a[href^="/service-catalog/"]').first();
  await expect(service).toBeVisible();
  await service.click();
  await expect(page.getByRole("link", { name: "All services" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: testInfo.outputPath("catalogue-mobile.png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});
