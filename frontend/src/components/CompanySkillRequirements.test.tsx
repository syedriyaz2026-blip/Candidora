import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Row } from "../api";
import { send } from "../api";
import { CompanySkillRequirements } from "./CompanySkillRequirements";

vi.mock("../api", async (importOriginal) => {
  const original = await importOriginal<typeof import("../api")>();
  return { ...original, send: vi.fn() };
});

describe("company skill requirements", () => {
  beforeEach(() => vi.mocked(send).mockReset());

  it("shows a newly refreshed parent job without remounting the editor", () => {
    const reloadJobs = vi.fn();
    const view = render(
      <CompanySkillRequirements
        jobs={[]}
        loading={false}
        error=""
        reloadJobs={reloadJobs}
      />,
    );
    expect(screen.getByText("No company jobs")).toBeInTheDocument();

    const createdJob = {
      id: "job-1",
      created_at: "2026-11-04T00:00:00Z",
      updated_at: "2026-11-04T00:00:00Z",
      title: "Platform Engineer",
      lifecycle_status: "DRAFT",
    } satisfies Row;
    view.rerender(
      <CompanySkillRequirements
        jobs={[createdJob]}
        loading={false}
        error=""
        reloadJobs={reloadJobs}
      />,
    );

    expect(
      screen.getByRole("option", { name: "Platform Engineer · DRAFT" }),
    ).toBeInTheDocument();
    expect(screen.queryByText("No company jobs")).not.toBeInTheDocument();
  });

  it("patches the selected job requirements and refreshes the shared query", async () => {
    vi.mocked(send).mockResolvedValue({ ok: true });
    const reloadJobs = vi.fn();
    const job = {
      id: "job-1",
      created_at: "2026-11-04T00:00:00Z",
      updated_at: "2026-11-04T00:00:00Z",
      title: "Platform Engineer",
      lifecycle_status: "DRAFT",
    } satisfies Row;
    render(
      <CompanySkillRequirements
        jobs={[job]}
        loading={false}
        error=""
        reloadJobs={reloadJobs}
      />,
    );

    fireEvent.change(screen.getByLabelText("Requirements job"), {
      target: { value: "job-1" },
    });
    fireEvent.change(screen.getByLabelText("Mandatory skills"), {
      target: { value: "Python, SQL" },
    });
    fireEvent.change(screen.getByLabelText("Preferred skills"), {
      target: { value: "FastAPI" },
    });
    fireEvent.change(screen.getByLabelText("Mandatory skill proficiency"), {
      target: { value: '{"Python":"advanced"}' },
    });
    fireEvent.change(screen.getByLabelText("Preferred skill proficiency"), {
      target: { value: '{"FastAPI":"intermediate"}' },
    });
    fireEvent.click(screen.getByRole("button", { name: "Update and rescore" }));

    await waitFor(() =>
      expect(send).toHaveBeenCalledWith(
        "/company/jobs/job-1/requirements",
        {
          mandatory_skills: ["Python", "SQL"],
          preferred_skills: ["FastAPI"],
          mandatory_skill_proficiency: { Python: "advanced" },
          preferred_skill_proficiency: { FastAPI: "intermediate" },
        },
        "PATCH",
      ),
    );
    expect(reloadJobs).toHaveBeenCalledTimes(1);
  });
});
