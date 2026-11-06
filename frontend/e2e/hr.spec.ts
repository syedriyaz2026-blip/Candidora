import { expect, test } from "@playwright/test";

test("company HR connects employee setup, self-service attendance and leave", async ({ page }) => {
  test.setTimeout(180000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    if (response.url().includes("/api/") && response.status() >= 500) {
      errors.push(`${response.status()} ${response.url()}`);
    }
  });

  const registration = await page.request.post("/api/auth/register", {
    data: {
      name: "Browser HR Administrator",
      email: `hr-browser-${Date.now()}@example.com`,
      password: "Browser-HR-password-31415!",
      account_type: "company",
      organization_name: "Browser HR Test Company",
      organization_contact_email: "browser-hr@example.com",
    },
  });
  expect(registration.status(), await registration.text()).toBe(201);
  const session = await registration.json();
  const headers = { "X-CSRF-Token": session.csrf };
  const employee = await page.request.post("/api/people/employees", {
    headers,
    data: { user_id: session.user.id, employee_number: "BROWSER-HR-001" },
  });
  expect(employee.status(), await employee.text()).toBe(201);

  await page.goto("/hr");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.getByRole("tab", { name: "Attendance & leave", exact: true }).click();
  await page.getByLabel("Leave policy name", { exact: true }).fill("Browser annual leave");
  await page.getByLabel("Annual leave days", { exact: true }).fill("20");
  await page.getByRole("button", { name: "Create policy", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Leave policy created" })).toBeVisible();

  await page.goto("/people/self-service");
  await expect(page.getByRole("heading", { name: "My employee workspace" })).toBeVisible();
  await expect(page.getByText("BROWSER-HR-001", { exact: true })).toBeVisible();
  const workDate = new Date().toISOString().slice(0, 10);
  await page.getByLabel("Work date", { exact: true }).fill(workDate);
  await page.getByLabel("Hours", { exact: true }).fill("7.5");
  await page.getByLabel("Attendance note", { exact: true }).fill("Synthetic browser attendance");
  await page.getByRole("button", { name: "Submit", exact: true }).click();
  await expect.poll(async () => {
    const response = await page.request.get("/api/people/self-service");
    expect(response.status()).toBe(200);
    return (await response.json()).attendance.some((row: { hours: number }) => row.hours === 7.5);
  }).toBe(true);

  await page.getByLabel("Leave policy", { exact: true }).selectOption({ label: "Browser annual leave (20 left)" });
  await page.getByLabel("Leave start date", { exact: true }).fill(workDate);
  await page.getByLabel("Leave end date", { exact: true }).fill(workDate);
  await page.getByLabel("Leave days", { exact: true }).fill("1");
  await page.getByRole("button", { name: "Request", exact: true }).click();
  await expect.poll(async () => {
    const response = await page.request.get("/api/people/self-service");
    expect(response.status()).toBe(200);
    return (await response.json()).leave_requests.length;
  }).toBe(1);
  await page.reload();
  await expect(page.getByLabel("Leave policy", { exact: true }).getByRole("option", { name: "Browser annual leave (19 left)" })).toHaveCount(1);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("heading", { name: "My employee workspace" })).toBeVisible();
  await expect.poll(async () => {
    const sidebar = await page.locator(".sidebar").boundingBox();
    return !sidebar || sidebar.x + sidebar.width <= 1;
  }).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: "../.runtime/screenshots/employee-mobile.png", fullPage: true, animations: "disabled" });
  expect(errors).toEqual([]);
});
