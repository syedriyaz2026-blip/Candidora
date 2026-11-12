import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { canOpenWorkspacePath } from "../access";
import { setCsrf } from "../api";
import type { User } from "../api";
import { SupportDesk } from "./SupportDesk";

const original = {
  id: "ticket-1", subject: "Profile will not save", description: "Private requester details",
  status: "OPEN", priority: "NORMAL", category: "ACCOUNT", version: 1, can_reply: true,
  assigned_to_id: null as string | null, assigned_to_name: null as string | null,
  requester_name: "Riya", organization_name: "Example company", agency_name: null,
  created_at: "2026-11-12T10:00:00", updated_at: "2026-11-12T10:00:00",
  allowed_transitions: ["IN_PROGRESS", "RESOLVED"],
};
let ticket = structuredClone(original);
let replies: { id: string; body: string; author_kind: string; created_at: string }[] = [];
let events: object[] = [];
let failure = "";
let mutationError = "";
let empty = false;
const fetchMock = vi.fn();
function mount(path = "/support", managing = false) {
  return render(<MemoryRouter initialEntries={[path]}><Routes>
    <Route path={managing ? "/admin/support" : "/support"} element={<SupportDesk managing={managing} />} />
    <Route path={managing ? "/admin/support/:ticketId" : "/support/:ticketId"} element={<SupportDesk managing={managing} />} />
  </Routes></MemoryRouter>);
}
const page = (items: object[]) => ({ items, total: items.length, page: 1, page_size: 50 });
beforeEach(() => {
  ticket = structuredClone(original); replies = []; events = []; failure = ""; mutationError = ""; empty = false;
  setCsrf("support-csrf"); fetchMock.mockReset();
  fetchMock.mockImplementation(async (input: string, options: RequestInit = {}) => {
    const path = input.split("?")[0];
    if (options.method === "POST") {
      if (mutationError) return { ok: false, status: 409, json: async () => ({ detail: mutationError }) };
      const body = JSON.parse(String(options.body));
      if (path.endsWith("/replies")) replies.push({ id: "reply-1", body: body.body, author_kind: "REQUESTER", created_at: ticket.updated_at });
      else if (path.endsWith("/assignment")) { ticket.assigned_to_id = body.assigned_to_id; ticket.assigned_to_name = "Support operator"; }
      else if (path.endsWith("/status")) {
        ticket.status = body.status; ticket.can_reply = body.status !== "RESOLVED";
        ticket.allowed_transitions = body.status === "RESOLVED" ? ["OPEN", "CLOSED"] : ["RESOLVED"];
        events = [{ id: "event-1", action: "support.status_changed", actor_id: "operator", reason: body.reason,
          created_at: ticket.updated_at, previous_value: { status: "OPEN" }, new_value: { status: body.status } }];
      } else ticket = { ...ticket, ...body };
      ticket.version += 1;
      return { ok: true, json: async () => structuredClone(ticket) };
    }
    if (failure) return { ok: false, status: 503, json: async () => ({ detail: failure }) };
    const value = path.endsWith("/assignees") ? [{ id: "operator", name: "Support operator" }]
      : path.endsWith("/history") ? page(events) : path.endsWith("/replies") ? page(replies)
      : path.endsWith("/ticket-1") ? ticket : page(empty ? [] : [ticket]);
    return { ok: true, json: async () => structuredClone(value) };
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("M25 support desk", () => {
  it("opens a real detail route from the list and limits self-service requests", async () => {
    mount();
    fireEvent.click(await screen.findByRole("link", { name: original.subject }));
    expect(await screen.findByRole("heading", { name: "Conversation" })).toBeInTheDocument();
    expect(screen.getByLabelText("Reply")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Manage ticket" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Audit history" })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.every(([url]) => !url.includes("/admin/") && !url.includes("/history"))).toBe(true);
  });

  it("creates with accessible controls, CSRF, and no client-owned tenant fields", async () => {
    mount();
    fireEvent.click(screen.getByRole("button", { name: "New ticket" }));
    expect(screen.getByRole("button", { name: "Hide form" })).toHaveAttribute("aria-expanded", "true");
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "Help with my account" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "Reproduction steps" } });
    fireEvent.click(screen.getByRole("button", { name: "Create ticket" }));
    await screen.findByRole("heading", { name: "Help with my account" });
    const [, options] = fetchMock.mock.calls.find(([url, options]) => url === "/api/support/tickets" && options.method === "POST")!;
    expect(JSON.parse(options.body)).toEqual({ subject: "Help with my account", description: "Reproduction steps", category: "OTHER", priority: "NORMAL" });
    expect(options.headers.get("X-CSRF-Token")).toBe("support-csrf");
  });

  it("rejects whitespace locally and preserves creation inputs on failure", async () => {
    mount(); fireEvent.click(screen.getByRole("button", { name: "New ticket" }));
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "   " } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "Details" } });
    fireEvent.submit(screen.getByRole("button", { name: "Create ticket" }).closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 3 characters");
    expect(fetchMock.mock.calls.filter(([, options]) => options.method === "POST")).toHaveLength(0);
    mutationError = "Support unavailable";
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "Help needed" } });
    fireEvent.click(screen.getByRole("button", { name: "Create ticket" }));
    expect(await screen.findByText("Support unavailable")).toHaveAttribute("role", "alert");
    expect(screen.getByLabelText("Description")).toHaveValue("Details");
  });

  it("filters tickets, shows an empty state, and recovers from load errors", async () => {
    failure = "Service unavailable"; mount();
    expect(await screen.findByRole("alert")).toHaveTextContent(failure);
    failure = ""; empty = true;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(/No tickets yet/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "CLOSED" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/support/tickets?status=CLOSED&page=1", expect.anything()));
    expect(screen.getByRole("button", { name: "Previous tickets page" })).toBeDisabled();
  });

  it("sends replies, refreshes conversation, and preserves a conflicting draft", async () => {
    mount("/support/ticket-1");
    const input = await screen.findByLabelText("Reply");
    fireEvent.change(input, { target: { value: "New details" } });
    mutationError = "Ticket changed. Refresh the ticket before trying again.";
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ticket changed");
    await waitFor(() => expect(screen.getByLabelText("Reply")).toHaveValue("New details"));
    mutationError = "";
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByText("New details")).toBeInTheDocument();
    expect(screen.getByLabelText("Reply")).toHaveValue("");
    const [, options] = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/replies") && options.method === "POST")!;
    expect(JSON.parse(options.body)).toEqual({ body: "New details", expected_version: 1 });
  });

  it("offers authorized assignments and server-provided transitions with audit reasons", async () => {
    mount("/admin/support/ticket-1", true);
    fireEvent.change(await screen.findByLabelText("Assign to"), { target: { value: "operator" } });
    fireEvent.click(screen.getByRole("button", { name: "Save assignment" }));
    await screen.findByText("Assigned to: Support operator");
    expect(screen.queryByRole("option", { name: "closed" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Next status"), { target: { value: "RESOLVED" } });
    fireEvent.change(screen.getByLabelText("Reason for status change"), { target: { value: "Confirmed resolution" } });
    fireEvent.click(screen.getByRole("button", { name: "Update status" }));
    expect(await screen.findByText(/must reopen it/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Reply")).not.toBeInTheDocument();
    expect(await screen.findByText("Confirmed resolution")).toBeInTheDocument();
    const [, options] = fetchMock.mock.calls.find(([url, options]) => url.endsWith("/status") && options.method === "POST")!;
    expect(JSON.parse(options.body)).toEqual({ status: "RESOLVED", reason: "Confirmed resolution", expected_version: 2 });
  });

  it("does not display stale ticket content after a forbidden detail refresh", async () => {
    failure = "Ticket not found"; mount("/support/ticket-1");
    expect(await screen.findByRole("alert")).toHaveTextContent(failure);
    expect(screen.queryByLabelText("Reply")).not.toBeInTheDocument();
    expect(screen.queryByText(original.description)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Back to my tickets/ })).toHaveAttribute("href", "/support");
  });

  it("requires the support permission for the admin navigation entry", () => {
    const user = { id: "user", permissions: [], role: "candidate" } as unknown as User;
    expect(canOpenWorkspacePath(user, "/admin/support")).toBe(false);
    expect(canOpenWorkspacePath({ ...user, permissions: ["support.manage"] }, "/admin/support")).toBe(true);
  });
});
