import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { date, send, withQuery } from "../api";
import { Badge, Button, Field, PageHeader, Panel, useQuery } from "../ui";
import "./support.css";

type Ticket = {
  id: string; subject: string; description: string; category: string; priority: string;
  status: string; version: number; updated_at: string; created_at: string; can_reply: boolean;
  assigned_to_id?: string | null; assigned_to_name: string | null; requester_name?: string;
  organization_name?: string | null; agency_name?: string | null; allowed_transitions?: string[];
};
type Page<T> = { items: T[]; total: number; page: number; page_size: number };
type Reply = { id: string; body: string; author_kind: string; created_at: string };
type History = { id: string; action: string; actor_id: string; created_at: string; reason: string | null;
  previous_value: Record<string, string | null> | null; new_value: Record<string, string | null> | null };
type Assignee = { id: string; name: string };
type KnowledgeArticle = { id: string; title: string; category: string; summary: string; body: string; status: string; updated_at: string };
const statuses = ["OPEN", "IN_PROGRESS", "WAITING_ON_REQUESTER", "RESOLVED", "CLOSED"];
const label = (value: string) => value.toLowerCase().replaceAll("_", " ");

function Failure({ error, retry }: { error: string; retry: () => void }) {
  return <div className="support-error" role="alert"><p>{error}</p><Button variant="secondary" onClick={retry}>Try again</Button></div>;
}

function Pagination({ page, total, size, onChange, name }: {
  page: number; total: number; size: number; onChange: (page: number) => void; name: string;
}) {
  return <nav className="support-pagination" aria-label={`${name} pages`}>
    <Button variant="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label={`Previous ${name} page`}>Previous</Button>
    <span>Page {page} of {Math.max(1, Math.ceil(total / size))} · {total} {name}</span>
    <Button variant="secondary" disabled={page * size >= total} onClick={() => onChange(page + 1)} aria-label={`Next ${name} page`}>Next</Button>
  </nav>;
}

function CreateTicket() {
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState(false);
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ subject: "", description: "", category: "OTHER", priority: "NORMAL" });
  async function create(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    if (form.subject.trim().length < 3 || !form.description.trim()) {
      setError("Enter a subject of at least 3 characters and a description."); return;
    }
    lock.current = true; setBusy(true); setError("");
    try {
      const ticket = await send<Ticket>("/support/tickets", form);
      navigate(`/support/${ticket.id}`);
    } catch (err) { setError(err instanceof Error ? err.message : "Unable to create ticket"); }
    finally { lock.current = false; setBusy(false); }
  }
  return <Panel title="Need a hand?" action={<Button onClick={() => setExpanded(!expanded)} aria-expanded={expanded} aria-controls="support-create">{expanded ? "Hide form" : "New ticket"}</Button>}>
    <p>Describe your question. Your ticket and replies are shared with authorized support staff.</p>
    {expanded && <form id="support-create" className="support-form" onSubmit={create}>
      <Field label="Subject"><input required minLength={3} maxLength={160} value={form.subject} onChange={e => setForm({ ...form, subject: e.target.value })} /></Field>
      <div className="support-fields">
        <Field label="Category"><select value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>{["ACCOUNT", "APPLICATION", "EMPLOYMENT", "TECHNICAL", "OTHER"].map(value => <option key={value} value={value}>{label(value)}</option>)}</select></Field>
        <Field label="Priority"><select value={form.priority} onChange={e => setForm({ ...form, priority: e.target.value })}>{["LOW", "NORMAL", "HIGH"].map(value => <option key={value} value={value}>{label(value)}</option>)}</select></Field>
      </div>
      <Field label="Description"><textarea required maxLength={10000} rows={5} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></Field>
      <p className="muted">Include the steps and the result you expected. Keep passwords and access codes out of your ticket.</p>
      {error && <p role="alert">{error}</p>}
      <Button type="submit" busy={busy}>Create ticket</Button>
    </form>}
  </Panel>;
}

function TicketList({ managing }: { managing: boolean }) {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const base = managing ? "/admin/support" : "/support";
  const query = useQuery<Page<Ticket>>(withQuery(managing ? "/support/admin/tickets" : "/support/tickets", { status, page }));
  return <>
    {!managing && <KnowledgePanel />}
    {!managing && <CreateTicket />}
    <Panel title={managing ? "Authorized support queue" : "Your tickets"}>
      <Field label="Filter by status"><select value={status} onChange={e => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{statuses.map(value => <option value={value} key={value}>{label(value)}</option>)}</select></Field>
      {query.loading ? <p role="status">Loading tickets…</p> : query.error ? <Failure error={query.error} retry={query.reload} /> : <>
        {!query.data?.items.length ? <p role="status">{managing ? "No tickets in your authorized scope match this filter." : "No tickets yet for this filter. Create a ticket when you need help."}</p> :
          <ul className="support-tickets">{query.data.items.map(ticket => <li key={ticket.id}>
            <div><Link to={`${base}/${ticket.id}`}>{ticket.subject}</Link><p>{label(ticket.category)} · {label(ticket.priority)} priority{managing && ` · ${ticket.requester_name} · ${ticket.organization_name || ticket.agency_name || "Personal candidate support"}`}</p></div>
            <div><Badge>{ticket.status}</Badge><p>{ticket.assigned_to_name || "Unassigned"} · Updated {date(ticket.updated_at, true)}</p></div>
          </li>)}</ul>}
        <Pagination name="tickets" page={page} total={query.data?.total || 0} size={20} onChange={setPage} />
      </>}
    </Panel>
  </>;
}

function KnowledgePanel() {
  const [query, setQuery] = useState("");
  const knowledge = useQuery<Page<KnowledgeArticle>>(withQuery("/support/knowledge", { q: query }));
  return <Panel title="Knowledge base" action={<Button variant="secondary" onClick={knowledge.reload}>Refresh</Button>}>
    <p>Find answers about accounts, applications, employment, and platform use before opening a ticket.</p>
    <Field label="Search help articles"><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search by topic or keyword" /></Field>
    {knowledge.loading ? <p role="status">Loading help articles…</p> : knowledge.error ? <Failure error={knowledge.error} retry={knowledge.reload} /> : !knowledge.data?.items.length ? <p role="status">No published help articles match that search.</p> :
      <ul className="support-tickets">{knowledge.data.items.map(article => <li key={article.id}><div><strong>{article.title}</strong><p>{article.category} · {article.summary || article.body.slice(0, 140)}</p></div><small>Updated {date(article.updated_at, true)}</small></li>)}</ul>}
  </Panel>;
}

function TicketDetail({ ticketId, managing }: { ticketId: string; managing: boolean }) {
  const base = `${managing ? "/support/admin/tickets" : "/support/tickets"}/${encodeURIComponent(ticketId)}`;
  const detail = useQuery<Ticket>(base);
  const [replyPage, setReplyPage] = useState(1);
  const conversation = useQuery<Page<Reply>>(`${base}/replies?page=${replyPage}`);
  const [historyPage, setHistoryPage] = useState(1);
  const history = useQuery<Page<History>>(managing ? `${base}/history?page=${historyPage}` : "");
  const assignees = useQuery<Assignee[]>(managing ? `${base}/assignees` : "");
  const [body, setBody] = useState("");
  const [assignment, setAssignment] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [rating, setRating] = useState("5");
  const [feedback, setFeedback] = useState("");
  const ticket = detail.data;
  async function mutate(action: string, payload: object, success: () => void) {
    if (lock.current || !ticket) return;
    lock.current = true; setBusy(true); setError(""); setNotice("");
    try {
      await send(base + action, { ...payload, expected_version: ticket.version });
      success(); setNotice("Ticket updated.");
      detail.reload(); conversation.reload(); history.reload(); assignees.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update ticket");
      // Refresh the version after a conflict while retaining the user's draft.
      detail.reload();
    } finally { lock.current = false; setBusy(false); }
  }
  return <>
    <Link to={managing ? "/admin/support" : "/support"}>← Back to {managing ? "support queue" : "my tickets"}</Link>
    {error && <p role="alert" className="support-error">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {detail.loading ? <p role="status">Loading ticket…</p> : detail.error ? <Failure error={detail.error} retry={detail.reload} /> : ticket && <>
      <Panel title={ticket.subject} action={<Badge>{ticket.status}</Badge>}>
        <p className="muted">{label(ticket.category)} · {label(ticket.priority)} priority · Created {date(ticket.created_at, true)}</p>
        {managing && <p>Requested by {ticket.requester_name} · {ticket.organization_name || ticket.agency_name || "Personal candidate support"}</p>}
        <p>Assigned to: {ticket.assigned_to_name || "Unassigned"}</p>
        <p className="support-body">{ticket.description}</p>
      </Panel>
      {managing && <Panel title="Manage ticket">
        <div className="support-management">
          <form className="support-form" onSubmit={e => { e.preventDefault(); void mutate("/assignment", { assigned_to_id: (assignment ?? ticket.assigned_to_id) || null }, () => setAssignment(null)); }}>
            {assignees.error ? <Failure error={assignees.error} retry={assignees.reload} /> : <>
              <Field label="Assign to"><select value={assignment ?? ticket.assigned_to_id ?? ""} disabled={busy || assignees.loading || ticket.status === "CLOSED"} onChange={e => setAssignment(e.target.value)}>
                <option value="">Unassigned</option>
                {ticket.assigned_to_id && !assignees.data?.some(person => person.id === ticket.assigned_to_id) && <option value={ticket.assigned_to_id} disabled>{ticket.assigned_to_name} (no longer eligible)</option>}
                {assignees.data?.map(person => <option value={person.id} key={person.id}>{person.name}</option>)}
              </select></Field>
              <Button type="submit" busy={busy} disabled={assignees.loading || ticket.status === "CLOSED" || (assignment ?? ticket.assigned_to_id ?? "") === (ticket.assigned_to_id ?? "")}>Save assignment</Button>
            </>}
          </form>
          <form className="support-form" onSubmit={e => {
            e.preventDefault();
            if (reason.trim().length < 3) { setError("Enter a reason of at least 3 characters."); return; }
            void mutate("/status", { status, reason }, () => { setStatus(""); setReason(""); });
          }}>
            <Field label="Next status"><select required value={status} onChange={e => setStatus(e.target.value)}><option value="">Choose a transition</option>{ticket.allowed_transitions?.map(value => <option key={value} value={value}>{label(value)}</option>)}</select></Field>
            <Field label="Reason for status change"><textarea required minLength={3} maxLength={1000} value={reason} onChange={e => setReason(e.target.value)} /></Field>
            <Button type="submit" busy={busy} disabled={!status}>Update status</Button>
          </form>
        </div>
      </Panel>}
      <Panel title="Conversation">
        <p>All replies in this conversation are visible to the requester and authorized support staff.</p>
        {conversation.loading ? <p role="status">Loading replies…</p> : conversation.error ? <Failure error={conversation.error} retry={conversation.reload} /> : <>
          {!conversation.data?.items.length && <p>No replies yet.</p>}
          <ol className="support-replies">{conversation.data?.items.map(reply => <li key={reply.id}>
            <p><strong>{reply.author_kind === "SUPPORT" ? "Support team" : "Requester"}</strong> · {date(reply.created_at, true)}</p>
            <p className="support-body">{reply.body}</p>
          </li>)}</ol>
          <Pagination name="replies" page={replyPage} total={conversation.data?.total || 0} size={50} onChange={setReplyPage} />
        </>}
        {ticket.can_reply ? <form className="support-form" onSubmit={e => {
          e.preventDefault();
          if (!body.trim()) { setError("Enter a reply before sending."); return; }
          void mutate("/replies", { body }, () => { setBody(""); setReplyPage(Math.floor((conversation.data?.total || 0) / 50) + 1); });
        }}>
          <Field label="Reply"><textarea required maxLength={10000} rows={4} value={body} onChange={e => setBody(e.target.value)} /></Field>
          <Button type="submit" busy={busy} disabled={!body.trim() || conversation.loading || !!conversation.error}>Send reply</Button>
        </form> : <p role="status">This ticket is {label(ticket.status)}. Support must reopen it before more replies can be added.</p>}
      </Panel>
      {!managing && ticket.status === "CLOSED" && <Panel title="How did we do?">
        <p>Share a rating so the support team can improve future responses.</p>
        <form className="support-form" onSubmit={async event => {
          event.preventDefault(); setError(""); setNotice("");
          try { await send(`/support/tickets/${encodeURIComponent(ticket.id)}/feedback`, { rating: Number(rating), comment: feedback }); setNotice("Thanks for your feedback."); }
          catch (err) { setError(err instanceof Error ? err.message : "Unable to submit feedback"); }
        }}>
          <Field label="Rating"><select value={rating} onChange={event => setRating(event.target.value)}>{[5, 4, 3, 2, 1].map(value => <option key={value} value={value}>{value} / 5</option>)}</select></Field>
          <Field label="Comment (optional)"><textarea maxLength={1000} rows={3} value={feedback} onChange={event => setFeedback(event.target.value)} /></Field>
          <Button type="submit">Send feedback</Button>
        </form>
      </Panel>}
      {managing && <Panel title="Audit history">
        <p>Status reasons and audit details are visible only to authorized support staff.</p>
        {history.loading ? <p role="status">Loading history…</p> : history.error ? <Failure error={history.error} retry={history.reload} /> : <>
          <ol className="support-replies">{history.data?.items.map(event => <li key={event.id}>
            <strong>{label(event.action.replace("support.", ""))}</strong> · {date(event.created_at, true)}
            <p>Actor: {event.actor_id}</p>
            {event.previous_value?.status && <p>{label(event.previous_value.status)} → {label(event.new_value?.status || "")}</p>}
            {event.action === "support.assigned" && <p>Assignment: {assignees.data?.find(person => person.id === event.new_value?.assigned_to_id)?.name || event.new_value?.assigned_to_id || "Unassigned"}</p>}
            {event.reason && <p className="support-body">{event.reason}</p>}
          </li>)}</ol>
          <Pagination name="events" page={historyPage} total={history.data?.total || 0} size={50} onChange={setHistoryPage} />
        </>}
      </Panel>}
    </>}
  </>;
}

export function SupportDesk({ managing = false }: { managing?: boolean }) {
  const { ticketId } = useParams();
  return <div className="support-desk">
    <PageHeader eyebrow="SUPPORT DESK" title={managing ? "Support queue" : "My support tickets"} description={managing ? "Review authorized tickets, coordinate replies, and record resolution decisions." : "Ask for help and follow the conversation through resolution."} />
    {ticketId ? <TicketDetail key={`${managing}:${ticketId}`} ticketId={ticketId} managing={managing} /> : <TicketList key={String(managing)} managing={managing} />}
  </div>;
}
