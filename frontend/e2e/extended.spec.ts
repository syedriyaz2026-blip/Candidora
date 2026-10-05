import { test, expect, type APIRequestContext } from "@playwright/test";

// One disposable account shared through a copied session, avoiding rate-limit bypasses.
test.describe.configure({ mode: "serial", timeout: 120000 });
test.use({ timezoneId: "Asia/Kolkata" });
const password = "Extended-browser-test-31415!";
const email = `extended-${Date.now()}@example.com`;
let csrf = "";
let cookies: Awaited<ReturnType<APIRequestContext["storageState"]>>["cookies"];

test.beforeAll(async ({ request }) => {
  const response = await request.post("/api/auth/register", {
    data: { name: "Extended QA Candidate", email, password },
  });
  expect(response.status(), await response.text()).toBe(201);
  csrf = (await response.json()).csrf;
  cookies = (await request.storageState()).cookies;
});

test.beforeEach(async ({ page }) => {
  await page.context().addCookies(cookies);
});

test.afterAll(async ({ request }) => {
  // Deletes only this suite's disposable account and its synthetic data.
  const cookie = cookies?.find((value) => value.name === "jobagent_session");
  if (!cookie) return;
  const response = await request.delete("/api/account", {
    headers: {
      "X-CSRF-Token": csrf,
      Cookie: `jobagent_session=${cookie.value}`,
    },
    data: { password, confirmation: "DELETE MY ACCOUNT" },
  });
  expect(response.status()).toBe(200);
});

test("templates and answer bank support create, edit and delete", async ({
  page,
}) => {
  await page.goto("/email-templates");
  await page
    .locator(".page-header")
    .getByRole("button", { name: "Add template", exact: true })
    .click();
  await page.getByLabel("Template name").fill("QA introduction");
  await page.getByLabel("Subject", { exact: true }).fill("Hello {{company}}");
  await page
    .getByLabel("Email body")
    .fill("Hello {{recruiter_name}}, I am {{candidate_name}}.");
  await page
    .getByRole("button", { name: "Save template", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Edit QA introduction", exact: true })
    .click();
  await page.getByLabel("Template name").fill("QA edited template");
  await page
    .getByRole("button", { name: "Save template", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "QA edited template", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Delete record", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Confirm", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "QA edited template", exact: true }),
  ).toHaveCount(0);

  await page.goto("/answer-bank");
  await page
    .locator(".page-header")
    .getByRole("button", { name: "Add answer", exact: true })
    .click();
  await page
    .getByLabel("Question", { exact: true })
    .fill("When can you start?");
  await page
    .getByLabel("Your answer", { exact: true })
    .fill("After a mutually agreed notice period.");
  await page.getByRole("button", { name: "Save answer", exact: true }).click();
  await page
    .getByRole("button", { name: "Edit When can you start?", exact: true })
    .click();
  await page
    .getByLabel("Your answer", { exact: true })
    .fill("Thirty days after an accepted offer.");
  await page.getByRole("button", { name: "Save answer", exact: true }).click();
  await expect(
    page.getByText("Thirty days after an accepted offer.", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Delete record", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Confirm", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "When can you start?", exact: true }),
  ).toHaveCount(0);
});

test("matching preferences and notification settings persist after reload", async ({
  page,
}) => {
  await page.goto("/settings");
  await page.getByLabel("skills weight percent", { exact: true }).fill("50");
  await expect(
    page.getByRole("button", { name: "Save matching preferences" }),
  ).toBeDisabled();
  await page
    .getByLabel("experience weight percent", { exact: true })
    .fill("10");
  await page.getByRole("button", { name: "Save matching preferences" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Matching preferences saved" }),
  ).toBeVisible();
  await page
    .getByRole("switch", { name: "Daily summary", exact: true })
    .click();
  await expect(
    page.getByRole("status").filter({ hasText: "Summary preference saved" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByLabel("skills weight percent", { exact: true }),
  ).toHaveValue("50");
  await expect(
    page.getByLabel("experience weight percent", { exact: true }),
  ).toHaveValue("10");
  await expect(
    page.getByRole("switch", { name: "Daily summary", exact: true }),
  ).toHaveAttribute("aria-checked", "false");
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Export my data", exact: true })
    .click();
  await (await download).saveAs("../.runtime/extended-browser-export.json");
  const response = await page.request.get("/api/account/export");
  expect(await response.text()).not.toContain("password_hash");
});

test("role outreach controls persist without authorizing email", async ({
  page,
}) => {
  const template = await page.request.post("/api/email-templates", {
    headers: { "X-CSRF-Token": csrf },
    data: {
      name: "QA draft template",
      subject: "Interest in {{job_title}}",
      body: "Hello {{recruiter_name}}",
    },
  });
  expect(template.status()).toBe(201);
  await page.goto("/roles/new");
  await page
    .getByLabel("Role name", { exact: true })
    .fill("QA independent role");
  await page
    .getByLabel("Outreach template", { exact: true })
    .selectOption({ label: "QA draft template" });
  await page
    .getByRole("switch", { name: "Prepare outreach drafts", exact: true })
    .click();
  await page
    .getByLabel("Outreach provider", { exact: true })
    .selectOption("outlook");
  await page
    .getByLabel("Daily outreach draft limit", { exact: true })
    .fill("3");
  await page.getByRole("button", { name: "Create role", exact: true }).click();
  await page
    .getByRole("link", { name: "Edit QA independent role", exact: true })
    .click();
  await expect(
    page.getByRole("switch", { name: "Prepare outreach drafts", exact: true }),
  ).toHaveAttribute("aria-checked", "true");
  await expect(
    page.getByLabel("Outreach provider", { exact: true }),
  ).toHaveValue("outlook");
  await expect(
    page.getByLabel("Daily outreach draft limit", { exact: true }),
  ).toHaveValue("3");
  expect(await (await page.request.get("/api/emails")).json()).toEqual([]);
});

test("contact text is escaped and follow-up editing preserves local time", async ({
  page,
}) => {
  await page.goto("/contacts");
  await page
    .locator(".page-header")
    .getByRole("button", { name: "Add contact", exact: true })
    .click();
  const name = "<img src=x onerror=alert(1)> QA";
  await page.getByLabel("Full name", { exact: true }).fill(name);
  await page.getByLabel("Company", { exact: true }).fill("QA Example Labs");
  await page
    .getByLabel("Business email", { exact: true })
    .fill("careers@example.com");
  await page
    .getByLabel("Contact source / public URL")
    .fill("Synthetic contact, never send");
  await page
    .getByLabel("Follow-up date", { exact: true })
    .fill("2030-06-01T09:30");
  await page.getByRole("button", { name: "Save contact", exact: true }).click();
  await expect(page.getByText(name, { exact: true })).toBeVisible();
  await expect(page.locator("img[src='x']")).toHaveCount(0);
  await page.getByRole("button", { name: "Edit " + name, exact: true }).click();
  await expect(page.getByLabel("Follow-up date", { exact: true })).toHaveValue(
    "2030-06-01T09:30",
  );
});
