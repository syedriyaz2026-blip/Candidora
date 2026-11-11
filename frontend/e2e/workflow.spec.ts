import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

test("candidate workflow: resume, role, import, matching, manual application and outreach", async ({
  page,
}) => {
  const email = `browser-${Date.now()}@example.com`;
  await page.goto("/login");
  await page.getByRole("button", { name: "Candidate portal" }).click();
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Full name").fill("Browser Candidate");
  await page.getByLabel("Email address").fill(email);
  await page
    .getByLabel("Password", { exact: true })
    .fill("Browser-test-Password-31415!");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Candidate lifecycle", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "My profile", exact: true }).click();
  await page.getByLabel("Phone", { exact: true }).fill("2025550142");
  await page.getByLabel("Years of experience", { exact: true }).fill("4");
  await page
    .getByLabel("All skills", { exact: false })
    .fill("Python, FastAPI, SQL, Docker");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "Profile saved" }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Resumes", exact: true })
    .first()
    .click();
  await page.getByLabel("Upload resume file").setInputFiles({
    name: "browser-resume.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Browser Candidate\nbrowser@example.com\n4 years of experience in Python FastAPI SQL Docker\nEducation\nBachelor of Computer Science",
    ),
  });
  await expect(
    page.getByRole("dialog", { name: "Review your resume" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm corrections" }).click();
  await page.getByRole("link", { name: "Job roles", exact: true }).click();
  await page.getByRole("link", { name: "Add role", exact: true }).click();
  await page
    .getByLabel("Role name", { exact: true })
    .fill("Browser Python Developer");
  await page
    .getByLabel("Search keywords", { exact: false })
    .fill("Python, FastAPI");
  await page
    .getByLabel("Required skills", { exact: false })
    .fill("Python, SQL");
  await page
    .getByLabel("Resume", { exact: true })
    .selectOption({ label: "browser-resume" });
  await page.getByRole("checkbox", { name: /^Manual import Enabled/ }).check();
  await page.getByRole("button", { name: "Create role", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Browser Python Developer" }),
  ).toBeVisible();
  await page
    .getByRole("link", { name: "Edit Browser Python Developer" })
    .click();
  await expect(
    page.getByLabel("Search keywords", { exact: false }),
  ).toHaveValue("Python, FastAPI");
  await page.getByRole("link", { name: "Discover jobs", exact: true }).click();
  await page.getByRole("button", { name: "Import job", exact: true }).click();
  await page
    .getByLabel("Job title", { exact: true })
    .fill("Browser Backend Engineer");
  await page
    .getByLabel("Company", { exact: true })
    .fill("Browser Example Labs");
  await page.getByLabel("Location", { exact: true }).fill("Remote");
  await page
    .getByLabel("Application URL")
    .fill("https://example.com/jobs/browser-e2e");
  await page
    .getByLabel("Job source", { exact: true })
    .selectOption({ label: "Manual import" });
  await page.getByLabel("Source job ID").fill("browser-001");
  await page
    .getByLabel("Required skills (comma separated)")
    .fill("Python, FastAPI, SQL");
  await page
    .getByLabel("Job description")
    .fill(
      "Develop Python services using FastAPI and SQL. We value thoughtful engineering and communication.",
    );
  await page.getByRole("button", { name: "Import & match" }).click();
  await expect(
    page.getByRole("link", { name: "Browser Backend Engineer", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Shortlist Browser Backend Engineer" })
    .click();
  await page
    .getByLabel("Apply with this role")
    .selectOption({ label: "Browser Python Developer" });
  await page.getByRole("button", { name: "Shortlist", exact: true }).click();
  await page.getByRole("button", { name: "Prepare application" }).click();
  await expect(
    page.getByText("Manual submission", { exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByText("manual review", { exact: true }).first(),
  ).toBeVisible();
  await page
    .getByLabel("What happened?")
    .fill("Submitted in a test workflow; no real employer contacted.");
  await page.getByRole("button", { name: "Save status" }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "evidence" }),
  ).toBeVisible();
  await page
    .getByLabel("Confirmation / evidence", { exact: false })
    .fill("E2E test-only confirmation reference");
  await page.getByRole("button", { name: "Save status" }).click();
  await expect(
    page.getByText("applied", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "Contacts", exact: true }).click();
  await page.getByRole("button", { name: "Add contact", exact: true }).click();
  await page.getByLabel("Full name", { exact: true }).fill("Example Recruiter");
  await page
    .getByLabel("Company", { exact: true })
    .fill("Browser Example Labs");
  await page
    .getByLabel("Business email", { exact: true })
    .fill("recruiter@example.com");
  await page
    .getByLabel("Contact source / public URL", { exact: false })
    .fill("Synthetic browser test contact, do not send");
  await page.getByRole("button", { name: "Save contact" }).click();
  await page.getByRole("link", { name: "Email outreach", exact: true }).click();
  await page.getByRole("button", { name: "Compose email" }).click();
  await page
    .getByLabel("To", { exact: true })
    .selectOption({ label: "Example Recruiter · Browser Example Labs" });
  await page
    .getByLabel("Subject", { exact: true })
    .fill("Test-only introduction");
  await page
    .getByLabel("Message", { exact: true })
    .fill("Hello, this is a draft-only test. No email should be sent.");
  await page.getByRole("button", { name: "Create draft" }).click();
  await expect(page.getByText("Test-only introduction").first()).toBeVisible();
  await page
    .getByRole("button", { name: "Preview Test-only introduction" })
    .click();
  await expect(
    page.getByRole("button", { name: "Authorize & send" }),
  ).toBeDisabled();
  await page.getByRole("button", { name: "Close dialog" }).click();
  await page.getByRole("link", { name: "Schedules", exact: true }).click();
  await page.getByRole("button", { name: "Add schedule" }).click();
  await page
    .getByLabel("Job role", { exact: true })
    .selectOption({ label: "Browser Python Developer" });
  await page.getByRole("switch", { name: "Schedule enabled" }).click();
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("paused", { exact: true })).toBeVisible();
  await page.screenshot({
    path: "../.runtime/screenshots/workflow-schedule.png",
    fullPage: true,
  });
});

test("demo dashboard, navigation, dark theme and mobile layout", async ({
  page,
}) => {
  // Includes eighteen route transitions, screenshots and Chromium context teardown.
  test.setTimeout(120000);
  const credentials = readFileSync(
    resolve("..", ".runtime", "demo-login.txt"),
    "utf8",
  );
  const password = credentials.match(/Candidate password: (.+)/)![1].trim();
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/login");
  await page.getByRole("button", { name: "Candidate portal" }).click();
  await page.getByLabel("Email address").fill("demo@example.com");
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByText("Alex Morgan", { exact: false }),
  ).toBeVisible();
  await page.screenshot({
    path: "../.runtime/screenshots/dashboard-desktop.png",
    fullPage: true,
  });
  for (const route of [
    "/roles",
    "/jobs",
    "/applications",
    "/resumes",
    "/sources",
    "/connections",
    "/profile",
    "/contacts",
    "/emails",
    "/answer-bank",
    "/email-templates",
    "/scheduler",
    "/automation",
    "/companies",
    "/notifications",
    "/settings",
    "/admin",
    "/system-health",
  ]) {
    await page.goto(route);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(
      page.getByRole("alert").filter({ hasText: "We couldn’t load this page" }),
    ).toHaveCount(0);
  }
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("body")).toHaveCSS(
    "background-color",
    "rgb(17, 24, 32)",
  );
  await expect(page.locator(".panel-heading h2").first()).toHaveCSS(
    "color",
    "rgb(244, 239, 230)",
  );
  await page.screenshot({
    path: "../.runtime/screenshots/dashboard-dark.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Switch to light mode" }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(async () => {
    const sidebar = await page.locator(".sidebar").boundingBox();
    return !sidebar || sidebar.x + sidebar.width <= 1;
  }).toBe(true);
  await page.screenshot({
    path: "../.runtime/screenshots/dashboard-mobile.png",
    fullPage: true,
    animations: "disabled",
  });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(overflow).toBe(false);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("link", { name: "Job roles", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "A role for every ambition." }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
