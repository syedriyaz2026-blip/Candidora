import { describe, expect, it } from "vitest";
import type { User } from "./api";
import { canOpenWorkspacePath, isPlatformOperator, workspacePath } from "./access";

const user = (role: string, permissions: string[] = []) => ({ id: "actor", role, primary_role: role, permissions } as User);

describe("workspace role and permission boundaries", () => {
  it("keeps tenant administrators in their own workspace even with assessment permissions", () => {
    const hr = user("hr_admin", ["assessment.read"]);
    expect(isPlatformOperator(hr)).toBe(false);
    expect(workspacePath(hr)).toBe("/company");
    expect(workspacePath(user("agency_admin", ["assessment.read"]))).toBe("/agency");
    expect(workspacePath(user("manager"))).toBe("/hr");
  });

  it("gives specialist administrators a reachable landing page", () => {
    for (const role of ["security_admin", "billing_admin", "support_admin", "assessment_admin", "platform_operations_admin"]) {
      expect(workspacePath(user(role))).toBe("/admin/platform");
    }
    expect(workspacePath(user("employee"))).toBe("/people/self-service");
    expect(workspacePath(user("candidate"))).toBe("/candidate");
  });

  it("uses explicit endpoint permissions for focused admin pages", () => {
    const assessment = user("assessment_admin", ["assessment.read"]);
    expect(canOpenWorkspacePath(assessment, "/admin/platform/assessment")).toBe(true);
    expect(canOpenWorkspacePath(assessment, "/admin/platform/operations")).toBe(false);
    expect(canOpenWorkspacePath(assessment, "/system-health")).toBe(false);
    expect(canOpenWorkspacePath(user("support_admin", ["leads.read"]), "/admin/leads")).toBe(true);
  });
});
