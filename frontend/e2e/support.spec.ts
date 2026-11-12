import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

test("support connects requester creation, operator resolution and mobile history", async ({ page }, testInfo) => {
  test.skip(process.env.APP_ENV !== "testing" || !process.env.DATABASE_URL?.includes(".runtime"), "Requires isolated browser test database");
  test.setTimeout(180000);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  const email = `module-browser-${Date.now()}@example.com`;
  const registered = await page.request.post("/api/auth/register", {
    data: { name: "Module Browser Operator", email, password: "Module-Browser-Only-82367!", account_type: "candidate" },
  });
  expect(registered.status(), await registered.text()).toBe(201);
  const session = await registered.json();

  await page.goto("/support");
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  await page.getByLabel("Subject", { exact: true }).fill("Interview appointment help");
  await page.getByLabel("Description", { exact: true }).fill("Please help me confirm the interview appointment shown in my application.");
  await page.getByLabel("Category", { exact: true }).selectOption("APPLICATION");
  await page.getByRole("button", { name: "Create ticket", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Interview appointment help", exact: true })).toBeVisible();
  const ticketId = new URL(page.url()).pathname.split("/").pop()!;
  await page.getByLabel("Reply", { exact: true }).fill("The application reference is visible in my account.");
  const replySaved = page.waitForResponse(response => response.request().method() === "POST" && response.url().endsWith(`/support/tickets/${ticketId}/replies`));
  await page.getByRole("button", { name: "Send reply", exact: true }).click();
  expect((await replySaved).status()).toBe(201);
  await page.reload();
  await expect(page.locator(".support-replies").getByText("The application reference is visible in my account.", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Interview appointment help", exact: true })).toBeVisible();
  await expect(page.getByText("Loading ticket…", { exact: true })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("support-requester-desktop.png"), fullPage: true, animations: "disabled" });

  const root = path.resolve(process.cwd(), "..");
  execFileSync(path.join(root, ".venv", "Scripts", "python.exe"), [path.join(root, "scripts", "e2e_module_fixture.py"), email], {
    cwd: root, env: process.env, timeout: 60000,
  });
  await page.goto(`/admin/support/${ticketId}`);
  await page.getByLabel("Assign to", { exact: true }).selectOption(session.user.id);
  await page.getByRole("button", { name: "Save assignment", exact: true }).click();
  await expect.poll(async () => (await (await page.request.get(`/api/support/admin/tickets/${ticketId}`)).json()).assigned_to_id).toBe(session.user.id);
  await expect(page.getByRole("button", { name: "Save assignment", exact: true })).toBeDisabled();
  await page.getByLabel("Next status", { exact: true }).selectOption("IN_PROGRESS");
  await page.getByLabel("Reason for status change", { exact: true }).fill("Reviewing the candidate appointment.");
  await page.getByRole("button", { name: "Update status", exact: true }).click();
  await expect.poll(async () => (await (await page.request.get(`/api/support/admin/tickets/${ticketId}`)).json()).status).toBe("IN_PROGRESS");
  await expect(page.getByText("Reviewing the candidate appointment.", { exact: true })).toBeVisible();
  await page.getByLabel("Reply", { exact: true }).fill("The appointment has been confirmed with the hiring team.");
  await page.getByRole("button", { name: "Send reply", exact: true }).click();
  await expect(page.getByText("The appointment has been confirmed with the hiring team.", { exact: true })).toBeVisible();
  await page.getByLabel("Next status", { exact: true }).selectOption("RESOLVED");
  await page.getByLabel("Reason for status change", { exact: true }).fill("Appointment confirmed and requester informed.");
  await page.getByRole("button", { name: "Update status", exact: true }).click();
  await expect.poll(async () => (await (await page.request.get(`/api/support/admin/tickets/${ticketId}`)).json()).status).toBe("RESOLVED");

  await page.goto(`/support/${ticketId}`);
  await expect(page.getByText("The appointment has been confirmed with the hiring team.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Reply", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Audit history", exact: true })).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(async () => {
    const sidebar = await page.locator(".sidebar").boundingBox();
    return !sidebar || sidebar.x + sidebar.width <= 1;
  }).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: testInfo.outputPath("support-requester-mobile.png"), fullPage: true, animations: "disabled" });
  await page.reload();
  await expect(page.getByText("The appointment has been confirmed with the hiring team.", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});
