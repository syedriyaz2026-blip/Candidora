import type { LucideIcon } from "lucide-react";
import { Building2, CheckCircle2, FileText, HeartPulse, LogOut, Star, UsersRound, WalletCards } from "lucide-react";

export const HR_TABS: ReadonlyArray<readonly [string, string, LucideIcon]> = [
  ["people", "People", UsersRound],
  ["organization", "Organization", Building2],
  ["monitoring", "Monitoring", HeartPulse],
  ["reports", "Reports", FileText],
  ["approvals", "Approvals", CheckCircle2],
  ["audit", "Audit", FileText],
  ["launch", "Launch gate", CheckCircle2],
  ["compliance", "Compliance", FileText],
  ["payroll", "Salary & payroll", WalletCards],
  ["leave", "Attendance & leave", HeartPulse],
  ["performance", "Performance", Star],
  ["exit", "Exit", LogOut],
  ["self", "My HR", UsersRound],
];
