import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { expect, test, type BrowserContext, type Page } from "@playwright/test";

test.describe.configure({ mode: "serial", timeout: 480000 });
test.use({ timezoneId: "Asia/Kolkata" });

const workspace = resolve("..");
const python = resolve(
  workspace,
  ".venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);
const fixtureScript = resolve(workspace, "scripts/e2e_recruitment_fixture.py");
const runId = `${Date.now()}-${process.pid}`;
const password = "Recruitment-browser-password-31415!";
const companyEmail = `recruitment-browser-company-${runId}@example.com`;
const agencyEmail = `recruitment-browser-agency-${runId}@example.com`;
const candidateEmail = `recruitment-browser-candidate-${runId}@example.com`;
const registeredEmails: string[] = [];

function runFixture(...args: string[]) {
  try {
    execFileSync(python, [fixtureScript, ...args], {
      cwd: workspace,
      stdio: "pipe",
      timeout: 120_000,
    });
  } catch (error) {
    const failure = error as Error & { stderr?: Buffer };
    const progress = failure.stderr?.toString().trim();
    throw new Error(
      `Recruitment fixture ${args[0]} failed${progress ? ` after: ${progress}` : ""}: ${failure.message}`,
    );
  }
}

function requireLocalBaseURL(baseURL: string | undefined) {
  if (!baseURL) throw new Error("Recruitment E2E requires a base URL");
  const hostname = new URL(baseURL).hostname;
  if (!["localhost", "127.0.0.1", "::1", "[::1]"].includes(hostname)) {
    throw new Error(
      `Recruitment E2E only provisions local environments, received ${hostname}`,
    );
  }
}

async function register(
  context: BrowserContext,
  account: {
    email: string;
    name: string;
    account_type?: "candidate" | "company" | "agency";
    organization_name?: string;
  },
) {
  const response = await context.request.post("/api/auth/register", {
    data: { ...account, password },
  });
  const body = await response.json();
  expect(response.status(), JSON.stringify(body)).toBe(201);
  registeredEmails.push(account.email);
  return body as { csrf: string; user: { id: string } };
}

function observe(page: Page, label: string, errors: string[]) {
  page.on("pageerror", (error) =>
    errors.push(`${label} page: ${error.message}`),
  );
  page.on("response", (response) => {
    if (response.url().includes("/api/") && response.status() >= 500) {
      errors.push(`${label} API: ${response.status()} ${response.url()}`);
    }
  });
}

test.afterAll(() => {
  const failures: string[] = [];
  for (const email of registeredEmails.reverse()) {
    try {
      runFixture("cleanup", "--email", email);
    } catch (error) {
      failures.push(`${email}: ${String(error)}`);
    }
  }
  if (failures.length) {
    throw new Error(
      `Recruitment fixture cleanup failed:\n${failures.join("\n")}`,
    );
  }
});

test("company and agency recruitment journeys reach candidate visibility and applicant review", async ({
  baseURL,
  browser,
}) => {
  requireLocalBaseURL(baseURL);
  runFixture("check-environment");
  const errors: string[] = [];
  const companyContext = await browser.newContext({ baseURL });
  const agencyContext = await browser.newContext({ baseURL });
  const candidateContext = await browser.newContext({ baseURL });
  const companyPage = await companyContext.newPage();
  const agencyPage = await agencyContext.newPage();
  const candidatePage = await candidateContext.newPage();
  observe(companyPage, "company", errors);
  observe(agencyPage, "agency", errors);
  observe(candidatePage, "candidate", errors);

  const companyName = `Recruitment Browser Company ${runId}`;
  const companyJobTitle = `Browser Platform Engineer ${runId}`;
  const agencyName = `Recruitment Browser Agency ${runId}`;
  const agencyJobTitle = `Browser Agency Backend Engineer ${runId}`;
  const candidateName = `Recruitment Browser Candidate ${runId}`;

  try {
    const companySession = await register(companyContext, {
      email: companyEmail,
      name: `Company Owner ${runId}`,
      account_type: "company",
      organization_name: companyName,
    });
    runFixture(
      "approve-employer",
      "--email",
      companyEmail,
      "--kind",
      "company",
    );

    await companyPage.goto("/company");
    await expect(
      companyPage.getByRole("heading", { name: "Hiring workspace" }),
    ).toBeVisible();
    await companyPage
      .getByRole("button", { name: "Create job", exact: true })
      .click();
    await companyPage
      .getByLabel("Job title", { exact: true })
      .fill(companyJobTitle);
    await companyPage.getByLabel("Company", { exact: true }).fill(companyName);
    await companyPage.getByLabel("Location", { exact: true }).fill("Bengaluru");
    await companyPage
      .getByLabel("Work mode", { exact: true })
      .selectOption("Hybrid");
    await companyPage
      .getByLabel("Job URL", { exact: true })
      .fill(`https://example.com/recruitment-browser/company-${runId}`);
    await companyPage
      .getByLabel("Skills", { exact: true })
      .fill("Python, FastAPI");
    await companyPage.getByLabel("Minimum salary").fill("1200000");
    await companyPage.getByLabel("Maximum salary").fill("1800000");
    await companyPage.getByLabel("Openings", { exact: true }).fill("2");
    await companyPage
      .getByLabel("Description", { exact: true })
      .fill(
        "Build reliable hiring platform APIs with Python, FastAPI, SQL, and thoughtful operational practices.",
      );
    const companyCreateResponse = companyPage.waitForResponse((response) =>
      response.url().endsWith("/api/company/jobs"),
    );
    await companyPage
      .getByRole("button", { name: "Submit for admin review", exact: true })
      .click();
    const companyCreate = await companyCreateResponse;
    expect(companyCreate.request().method()).toBe("POST");
    expect(companyCreate.status(), await companyCreate.text()).toBe(201);
    const companyJob = (await companyCreate.json()) as { id: string };
    await expect(
      companyPage.getByRole("row").filter({ hasText: companyJobTitle }),
    ).toContainText(/pending review/i);

    await companyPage
      .getByLabel("Requirements job")
      .selectOption(companyJob.id);
    await companyPage
      .getByLabel("Mandatory skills")
      .fill("Python, FastAPI, SQL");
    await companyPage.getByLabel("Preferred skills").fill("TypeScript");
    await companyPage
      .getByLabel("Mandatory skill proficiency")
      .fill('{"Python":"advanced"}');
    await companyPage
      .getByLabel("Preferred skill proficiency")
      .fill('{"TypeScript":"intermediate"}');
    const requirementsResponse = companyPage.waitForResponse((response) =>
      response
        .url()
        .endsWith(`/api/company/jobs/${companyJob.id}/requirements`),
    );
    await companyPage
      .getByRole("button", { name: "Update and rescore", exact: true })
      .click();
    const requirementsUpdate = await requirementsResponse;
    expect(requirementsUpdate.request().method()).toBe("PATCH");
    expect(requirementsUpdate.status()).toBe(200);
    const storedCompanyJobs =
      await companyContext.request.get("/api/company/jobs");
    expect(storedCompanyJobs.status()).toBe(200);
    const storedCompanyJob = (await storedCompanyJobs.json()).items.find(
      (job: { id: string }) => job.id === companyJob.id,
    );
    expect(storedCompanyJob.mandatory_skills).toEqual([
      "Python",
      "FastAPI",
      "SQL",
    ]);

    runFixture(
      "moderate-job",
      "--email",
      companyEmail,
      "--job-id",
      companyJob.id,
      "--state",
      "APPROVED",
    );
    await companyPage.reload();
    const companyRow = companyPage
      .getByRole("row")
      .filter({ hasText: companyJobTitle });
    await expect(companyRow).toContainText(/approved/i);
    const publishResponse = companyPage.waitForResponse((response) =>
      response.url().endsWith(`/api/jobs/${companyJob.id}/approval`),
    );
    await companyRow
      .getByRole("button", { name: "Publish", exact: true })
      .click();
    const published = await publishResponse;
    expect(published.request().method()).toBe("POST");
    expect(published.status(), await published.text()).toBe(200);
    await expect(
      companyPage.getByRole("row").filter({ hasText: companyJobTitle }),
    ).toContainText(/published/i);

    // Lifecycle controls and the postings table share one refreshed job list.
    const pauseResponse = companyPage.waitForResponse((response) =>
      response.url().endsWith(`/api/jobs/${companyJob.id}/approval`),
    );
    await companyPage
      .getByRole("button", { name: "Pause", exact: true })
      .click();
    expect((await pauseResponse).status()).toBe(200);
    await expect(companyRow).toContainText(/paused/i);
    const pausedJobs = await candidateContext.request.get(
      `/api/public/jobs?q=${encodeURIComponent(companyJobTitle)}`,
    );
    expect(pausedJobs.status()).toBe(200);
    expect(
      (await pausedJobs.json()).items.some(
        (job: { id: string }) => job.id === companyJob.id,
      ),
    ).toBe(false);
    const resumeResponse = companyPage.waitForResponse((response) =>
      response.url().endsWith(`/api/jobs/${companyJob.id}/approval`),
    );
    await companyPage
      .getByRole("button", { name: "Resume", exact: true })
      .click();
    expect((await resumeResponse).status()).toBe(200);
    await expect(companyRow).toContainText(/active|published/i);
    await companyPage.evaluate(() => window.scrollTo(0, 0));
    await companyPage.screenshot({
      path: "../.runtime/screenshots/recruitment-company-published.png",
      fullPage: true,
      animations: "disabled",
    });

    const candidateSession = await register(candidateContext, {
      email: candidateEmail,
      name: candidateName,
      account_type: "candidate",
    });
    await candidatePage.goto(`/jobs?q=${encodeURIComponent(companyJobTitle)}`);
    await expect(
      candidatePage.getByRole("link", { name: companyJobTitle, exact: true }),
    ).toBeVisible();

    await register(agencyContext, {
      email: agencyEmail,
      name: `Agency Owner ${runId}`,
      account_type: "agency",
      organization_name: agencyName,
    });
    runFixture("approve-employer", "--email", agencyEmail, "--kind", "agency");
    await agencyPage.goto("/agency");
    await expect(
      agencyPage.getByRole("heading", { name: agencyName }),
    ).toBeVisible();
    await expect(agencyPage.getByText(/^approved$/i).first()).toBeVisible();
    await agencyPage
      .getByRole("button", { name: "Create job", exact: true })
      .click();
    await agencyPage
      .getByLabel("Job title", { exact: true })
      .fill(agencyJobTitle);
    await agencyPage
      .getByLabel("Company", { exact: true })
      .fill("Synthetic Agency Client");
    await agencyPage.getByLabel("Location", { exact: true }).fill("Remote");
    await agencyPage
      .getByLabel("Work mode", { exact: true })
      .selectOption("Remote");
    await agencyPage
      .getByLabel("Job URL", { exact: true })
      .fill(`https://example.com/recruitment-browser/agency-${runId}`);
    await agencyPage.getByLabel("Skills", { exact: true }).fill("Python, APIs");
    await agencyPage
      .getByLabel("Description", { exact: true })
      .fill(
        "Recruiting for a backend engineer to build reliable Python services and well-tested APIs for a synthetic client.",
      );
    const agencyCreateResponse = agencyPage.waitForResponse((response) =>
      response.url().endsWith("/api/agency/jobs"),
    );
    await agencyPage
      .getByRole("button", { name: "Submit for review", exact: true })
      .click();
    const agencyCreate = await agencyCreateResponse;
    expect(agencyCreate.request().method()).toBe("POST");
    expect(agencyCreate.status(), await agencyCreate.text()).toBe(201);
    const agencyJob = (await agencyCreate.json()) as { id: string };
    await expect(
      agencyPage.getByRole("row").filter({ hasText: agencyJobTitle }),
    ).toContainText(/pending review/i);

    runFixture(
      "moderate-job",
      "--email",
      agencyEmail,
      "--job-id",
      agencyJob.id,
      "--state",
      "PUBLISHED",
    );
    const publicJobs = await candidateContext.request.get(
      `/api/public/jobs?q=${encodeURIComponent(agencyJobTitle)}`,
    );
    expect(publicJobs.status()).toBe(200);
    expect(
      (await publicJobs.json()).items.some(
        (job: { id: string }) => job.id === agencyJob.id,
      ),
    ).toBe(true);
    await candidatePage.goto(`/jobs?q=${encodeURIComponent(agencyJobTitle)}`);
    await expect(
      candidatePage.getByRole("link", { name: agencyJobTitle, exact: true }),
    ).toBeVisible();

    const roleResponse = await candidateContext.request.post("/api/roles", {
      headers: { "X-CSRF-Token": candidateSession.csrf },
      data: { name: `Browser Backend Role ${runId}` },
    });
    expect(roleResponse.status(), await roleResponse.text()).toBe(201);
    const role = (await roleResponse.json()) as { id: string };
    const applicationResponse = await candidateContext.request.post(
      "/api/applications",
      {
        headers: { "X-CSRF-Token": candidateSession.csrf },
        data: { job_id: agencyJob.id, role_id: role.id },
      },
    );
    expect(applicationResponse.status(), await applicationResponse.text()).toBe(
      201,
    );
    const application = (await applicationResponse.json()) as { id: string };
    const submitApplication = await candidateContext.request.post(
      `/api/applications/${application.id}/submit`,
      { headers: { "X-CSRF-Token": candidateSession.csrf } },
    );
    expect(submitApplication.status(), await submitApplication.text()).toBe(
      200,
    );

    await agencyPage.reload();
    const applicantRow = agencyPage
      .getByRole("row")
      .filter({ hasText: candidateName })
      .filter({ hasText: agencyJobTitle });
    await expect(applicantRow).toContainText(/submitted/i);
    const decisionResponse = agencyPage.waitForResponse((response) =>
      response
        .url()
        .endsWith(`/api/agency/applications/${application.id}/decision`),
    );
    await applicantRow
      .getByRole("button", { name: "Advance", exact: true })
      .click();
    const decision = await decisionResponse;
    expect(decision.request().method()).toBe("POST");
    expect(decision.status(), await decision.text()).toBe(200);
    const agencyApplications = await agencyContext.request.get(
      "/api/agency/applications",
    );
    expect(agencyApplications.status()).toBe(200);
    const reviewedApplication = (await agencyApplications.json()).find(
      (row: { id: string }) => row.id === application.id,
    );
    expect(reviewedApplication.status).toBe("INTERVIEW_APPROVED");
    await expect(applicantRow).toContainText(/interview approved/i);
    // The action scrolls to the right edge of the review table. Capture its
    // initial view and the fixed navigation at the document top for visual QA.
    await agencyPage.evaluate(() => {
      window.scrollTo(0, 0);
      document.querySelectorAll<HTMLElement>(".table-wrap").forEach((table) => { table.scrollLeft = 0; });
    });
    expect(await agencyPage.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await agencyPage.screenshot({
      path: "../.runtime/screenshots/recruitment-agency-reviewed.png",
      fullPage: true,
      animations: "disabled",
    });

    expect(errors).toEqual([]);
    expect(companySession.user.id).toBeTruthy();
  } finally {
    await Promise.all([
      companyContext.close(),
      agencyContext.close(),
      candidateContext.close(),
    ]);
  }
});
