import { useState } from "react";
import { MessageCircle, Send as SendIcon } from "lucide-react";
import { send } from "../api";
import { Button, Empty, Field, LoadState, PageHeader, Panel, useAction, useQuery } from "../ui";

type Participant = { id: string; name: string; email: string; portal?: string };
type Thread = { thread_id: string; subject: string; preview: string; unread_count: number; other_user?: Participant };
type Message = { id: string; sender_id: string; subject: string; body: string; created_at: string };
type Control = { other_user_id: string; muted: boolean; blocked: boolean; reported: boolean };

export function Messages() {
  const [threadId, setThreadId] = useState("");
  const [recipientId, setRecipientId] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [contextType, setContextType] = useState("WORKSPACE");
  const [contextId, setContextId] = useState("");
  const { data: threads, loading: threadsLoading, reload } = useQuery<Thread[]>("/messages/threads");
  const { data: participants } = useQuery<Participant[]>("/messages/participants");
  const { data: controls, reload: reloadControls } = useQuery<{ items: Control[] }>("/messages/controls");
  const { data: messages, loading: messagesLoading, reload: reloadMessages } = useQuery<{ items: Message[] }>(threadId ? `/messages?thread_id=${threadId}&page_size=100` : "");
  const { act, busy } = useAction();
  const activeThread = threads?.find((item) => item.thread_id === threadId);
  const activeControl = controls?.items?.find((item) => item.other_user_id === activeThread?.other_user?.id);

  const selectThread = (item: Thread) => {
    setThreadId(item.thread_id);
    setRecipientId(item.other_user?.id || "");
    setSubject(item.subject || "Re: conversation");
    void send(`/messages/threads/${item.thread_id}/read`).then(() => reload());
  };

  const submit = () => act(async () => {
    await send("/messages", { recipient_id: recipientId, subject: subject.trim(), body: body.trim(), thread_id: threadId || undefined, context_type: contextType, context_id: contextType === "WORKSPACE" ? undefined : contextId.trim() || undefined });
    setBody("");
    reload();
    reloadMessages();
  }, "Message sent");

  return <>
    <PageHeader eyebrow="IN-HOUSE COLLABORATION" title="Messages" description="A local inbox for candidates, agencies, and company teams. Interview, offer, pre-onboarding, and employee conversations stay together without SMTP." />
    <div className="split-layout">
      <Panel title="Conversations" subtitle="Hiring and employment workspace">
        <LoadState loading={threadsLoading} error="">
          {!threads?.length ? <Empty title="No conversations yet" text="Start a secure conversation with a connected hiring or employment participant." /> : <div className="stack-list">
            {threads.map((item) => <button className={`list-row ${item.thread_id === threadId ? "selected" : ""}`} key={item.thread_id} onClick={() => selectThread(item)}>
              <span className="list-row-icon"><MessageCircle size={16} /></span><span><strong>{item.other_user?.name || "Workspace participant"}</strong><small>{item.subject} · {item.preview}</small></span>{item.unread_count > 0 && <b>{item.unread_count}</b>}
            </button>)}
          </div>}
        </LoadState>
      </Panel>
      <Panel title={activeThread ? activeThread.subject : "New conversation"} subtitle={activeThread?.other_user ? `With ${activeThread.other_user.name}` : "Messages are private to connected workspace participants"}>
        {activeThread?.other_user && <div className="inline-actions"><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/messages/controls/${activeThread.other_user?.id}`, { muted: !activeControl?.muted, blocked: Boolean(activeControl?.blocked), reported: Boolean(activeControl?.reported), report_reason: activeControl?.reported ? "Participant reported from messaging workspace." : "" }, "PUT"); reloadControls(); }, activeControl?.muted ? "Conversation unmuted" : "Conversation muted")}>{activeControl?.muted ? "Unmute" : "Mute"}</Button><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/messages/controls/${activeThread.other_user?.id}`, { muted: Boolean(activeControl?.muted), blocked: !activeControl?.blocked, reported: Boolean(activeControl?.reported), report_reason: activeControl?.reported ? "Participant reported from messaging workspace." : "" }, "PUT"); reloadControls(); }, activeControl?.blocked ? "Participant unblocked" : "Participant blocked")}>{activeControl?.blocked ? "Unblock" : "Block"}</Button><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/messages/controls/${activeThread.other_user?.id}`, { muted: Boolean(activeControl?.muted), blocked: Boolean(activeControl?.blocked), reported: true, report_reason: "Reported by the participant from the messaging workspace." }, "PUT"); reloadControls(); }, "Participant reported")}>Report</Button></div>}
        {threadId && <div className="message-history">{messagesLoading ? <p>Loading conversation…</p> : messages?.items?.slice().reverse().map((item) => <article className="message-card" key={item.id}><small>{new Date(item.created_at).toLocaleString()}</small><p>{item.body}</p></article>)}</div>}
        <div className="form-grid">
          <Field label="Participant"><select value={recipientId} onChange={(event) => setRecipientId(event.target.value)} disabled={Boolean(threadId)}><option value="">Select a connected participant</option>{participants?.map((item) => <option key={item.id} value={item.id}>{item.name} — {item.email}</option>)}</select></Field>
          <Field label="Subject"><input value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="Interview follow-up, offer, onboarding…" /></Field>
          <Field label="Context"><select value={contextType} onChange={(event) => setContextType(event.target.value)}><option value="WORKSPACE">General workspace</option><option value="JOB">Job</option><option value="APPLICATION">Application</option><option value="PLACEMENT">Placement</option><option value="CONTRACT">Contract</option><option value="CANDIDATE">Candidate</option></select></Field>
          {contextType !== "WORKSPACE" && <Field label="Context ID" hint="Use the related job, application, placement, contract, or candidate ID"><input value={contextId} onChange={(event) => setContextId(event.target.value)} /></Field>}
          <Field label="Message"><textarea rows={6} value={body} onChange={(event) => setBody(event.target.value)} placeholder="Write a message for this hiring or employee workflow…" /></Field>
          <Button busy={busy} disabled={!recipientId || !subject.trim() || !body.trim()} onClick={submit}><SendIcon size={16} /> Send message</Button>
        </div>
      </Panel>
    </div>
  </>;
}

