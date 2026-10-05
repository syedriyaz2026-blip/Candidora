import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  Check,
  CheckCircle2,
  Edit3,
  Eye,
  FileText,
  Mail,
  Plus,
  Search,
  Send,
  Trash2,
  UsersRound,
  X,
} from "lucide-react";
import { date, dateTimeLocalToIso, send, toDateTimeLocal } from "../api";
import type { Row } from "../api";
import {
  Badge,
  Button,
  Confirm,
  Empty,
  Field,
  LoadState,
  Modal,
  PageHeader,
  Panel,
  useAction,
  useQuery,
} from "../ui";

type FieldDefinition = {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
  hint?: string;
};
const specifications: Record<
  string,
  {
    title: string;
    description: string;
    singular: string;
    fields: FieldDefinition[];
    empty: string;
  }
> = {
  contacts: {
    title: "Start with a real connection.",
    description:
      "Keep your legitimate business contacts and follow-ups in one place.",
    singular: "contact",
    empty: "A good conversation starts with the right contact.",
    fields: [
      { key: "name", label: "Full name", required: true },
      { key: "company", label: "Company", required: true },
      { key: "email", label: "Business email", type: "email", required: true },
      { key: "designation", label: "Designation" },
      {
        key: "source",
        label: "Contact source / public URL",
        required: true,
        hint: "Describe where you legitimately obtained this business contact.",
      },
      { key: "follow_up_at", label: "Follow-up date", type: "datetime-local" },
      {
        key: "consent",
        label:
          "This is a legitimate business contact authorized for my outreach",
        type: "checkbox",
      },
      { key: "contacted", label: "Already contacted", type: "checkbox" },
    ],
  },
  "email-templates": {
    title: "A thoughtful first impression.",
    description:
      "Create reusable templates, then personalize them for every conversation.",
    singular: "template",
    empty: "Find the words once. Make them personal every time.",
    fields: [
      { key: "name", label: "Template name", required: true },
      { key: "subject", label: "Subject", required: true },
      {
        key: "body",
        label: "Email body",
        type: "textarea",
        required: true,
        hint: "Available variables: {{candidate_name}}, {{company}}, {{job_title}}, {{job_url}}, {{skills}}, {{experience}}, {{recruiter_name}}, {{role_name}}",
      },
    ],
  },
  "answer-bank": {
    title: "Your experience, in your own words.",
    description:
      "Save reusable answers and make role-specific adjustments before applying.",
    singular: "answer",
    empty: "Give your future applications a head start.",
    fields: [
      { key: "question", label: "Question", required: true },
      { key: "category", label: "Category", required: true },
      { key: "answer", label: "Your answer", type: "textarea", required: true },
      { key: "role_id", label: "Applies to", type: "role" },
    ],
  },
};

function ResourceEditor({
  path,
  row,
  onClose,
  onSaved,
}: {
  path: string;
  row: Row | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const spec = specifications[path];
  const initial = Object.fromEntries(
    spec.fields.map((f) => [
      f.key,
      row?.[f.key] ??
        (f.type === "checkbox" ? false : f.key === "category" ? "General" : ""),
    ]),
  );
  if (initial.follow_up_at)
    initial.follow_up_at = toDateTimeLocal(String(initial.follow_up_at));
  const [form, setForm] = useState(initial);
  const roles = useQuery<Row[]>("/roles");
  const { act, busy } = useAction();
  return (
    <Modal
      title={(row ? "Edit " : "Add ") + spec.singular}
      onClose={onClose}
      wide={path === "email-templates"}
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            const values = { ...form };
            if ("role_id" in values) values.role_id ||= null;
            if ("follow_up_at" in values)
              values.follow_up_at = dateTimeLocalToIso(values.follow_up_at);
            await send(
              "/" + path + (row ? "/" + row.id : ""),
              values,
              row ? "PUT" : "POST",
            );
            onSaved();
            onClose();
          });
        }}
      >
        {spec.fields.map((f) =>
          f.type === "checkbox" ? (
            <label className="checkbox-line" key={f.key}>
              <input
                type="checkbox"
                checked={!!form[f.key]}
                onChange={(e) =>
                  setForm({ ...form, [f.key]: e.target.checked })
                }
              />
              {f.label}
            </label>
          ) : (
            <Field key={f.key} label={f.label} hint={f.hint}>
              {f.type === "textarea" ? (
                <textarea
                  required={f.required}
                  rows={7}
                  value={form[f.key]}
                  onChange={(e) =>
                    setForm({ ...form, [f.key]: e.target.value })
                  }
                />
              ) : f.type === "role" ? (
                <select
                  value={form[f.key] || ""}
                  onChange={(e) =>
                    setForm({ ...form, [f.key]: e.target.value })
                  }
                >
                  <option value="">Default — all roles</option>
                  {roles.data?.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  required={f.required}
                  type={f.type || "text"}
                  value={form[f.key]}
                  onChange={(e) =>
                    setForm({ ...form, [f.key]: e.target.value })
                  }
                />
              )}
            </Field>
          ),
        )}
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} type="submit">
            <Check size={16} /> Save {spec.singular}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function ResourcePage({ path }: { path: string }) {
  const spec = specifications[path];
  const query = useQuery<Row[]>("/" + path);
  const [editing, setEditing] = useState<Row | null | undefined>();
  const [remove, setRemove] = useState<Row | null>(null);
  const [search, setSearch] = useState("");
  const { act, busy } = useAction();
  const rows = query.data?.filter((r) =>
    JSON.stringify(r).toLowerCase().includes(search.toLowerCase()),
  );
  const Icon =
    path === "contacts"
      ? UsersRound
      : path === "email-templates"
        ? FileText
        : BookOpen;
  return (
    <>
      <PageHeader
        eyebrow={
          path === "contacts"
            ? "CONVERSATIONS THAT COUNT"
            : "YOUR WORDS, READY WHEN YOU ARE"
        }
        title={spec.title}
        description={spec.description}
      >
        <Button onClick={() => setEditing(null)}>
          <Plus size={17} /> Add {spec.singular}
        </Button>
      </PageHeader>
      {path === "contacts" && (
        <div className="info-strip">
          <UsersRound size={19} />
          <span>
            Store only public or user-authorized business contact information.
            Add a source so every contact has a clear origin.
          </span>
        </div>
      )}
      <Panel>
        <div className="filter-bar">
          <div className="search-input">
            <Search size={16} />
            <input
              aria-label={"Search " + path}
              placeholder={"Search " + path.replace("-", " ") + "…"}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <span className="muted">{rows?.length || 0} saved</span>
        </div>
        <LoadState {...query} retry={query.reload}>
          {rows?.length ? (
            path === "contacts" ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Contact</th>
                      <th>Company</th>
                      <th>Business email</th>
                      <th>Source</th>
                      <th>Follow-up</th>
                      <th>Status</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.id}>
                        <td>
                          <strong>{row.name}</strong>
                          <small>{row.designation}</small>
                        </td>
                        <td>{row.company}</td>
                        <td>{row.email}</td>
                        <td className="truncate" title={row.source}>
                          {row.source}
                        </td>
                        <td>{date(row.follow_up_at)}</td>
                        <td>
                          <Badge>
                            {row.contacted ? "Contacted" : "New contact"}
                          </Badge>
                        </td>
                        <td>
                          <div className="row-actions">
                            <button
                              className="icon-button"
                              aria-label={"Edit " + row.name}
                              onClick={() => setEditing(row)}
                            >
                              <Edit3 size={16} />
                            </button>
                            <button
                              className="icon-button danger-text"
                              aria-label={"Delete " + row.name}
                              onClick={() => setRemove(row)}
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="resource-list">
                {rows.map((row) => (
                  <article key={row.id}>
                    <div className="resource-icon">
                      <Icon size={20} />
                    </div>
                    <div className="resource-main">
                      <h3>{row.name || row.question}</h3>
                      <small>
                        {row.subject ||
                          row.category +
                            " · " +
                            (row.role_id ? "Role-specific" : "Default answer")}
                      </small>
                      <p>{row.body || row.answer}</p>
                    </div>
                    <div className="row-actions">
                      <button
                        className="icon-button"
                        aria-label={"Edit " + (row.name || row.question)}
                        onClick={() => setEditing(row)}
                      >
                        <Edit3 size={16} />
                      </button>
                      <button
                        className="icon-button danger-text"
                        aria-label="Delete record"
                        onClick={() => setRemove(row)}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )
          ) : (
            <Empty
              title={spec.empty}
              text={"Add your first " + spec.singular + " to get started."}
            />
          )}
        </LoadState>
      </Panel>
      {editing !== undefined && (
        <ResourceEditor
          path={path}
          row={editing}
          onClose={() => setEditing(undefined)}
          onSaved={query.reload}
        />
      )}
      {remove && (
        <Confirm
          title={"Delete " + spec.singular + "?"}
          text="This saved record will be permanently removed."
          onClose={() => setRemove(null)}
          busy={busy}
          onConfirm={() =>
            act(async () => {
              await send("/" + path + "/" + remove.id, undefined, "DELETE");
              query.reload();
              setRemove(null);
            }, "Record deleted")
          }
        />
      )}
    </>
  );
}
export function Contacts() {
  return <ResourcePage path="contacts" />;
}
export function EmailTemplates() {
  return <ResourcePage path="email-templates" />;
}
export function AnswerBank() {
  return <ResourcePage path="answer-bank" />;
}

function Compose({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: () => void;
}) {
  const contacts = useQuery<Row[]>("/contacts");
  const templates = useQuery<Row[]>("/email-templates");
  const jobs = useQuery("/jobs?page_size=100");
  const { act, busy } = useAction();
  const [form, setForm] = useState({
    contact_id: "",
    provider: "smtp",
    job_id: "",
    template_id: "",
    subject: "",
    body: "",
  });
  return (
    <Modal
      title="A personal note, thoughtfully prepared"
      onClose={onClose}
      wide
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await send("/emails", {
              ...form,
              job_id: form.job_id || null,
              template_id: form.template_id || null,
            });
            onSaved();
            onClose();
          }, "Draft created. Review it before authorizing a send.");
        }}
      >
        <div className="form-grid">
          <Field label="To">
            <select
              required
              value={form.contact_id}
              onChange={(e) => setForm({ ...form, contact_id: e.target.value })}
            >
              <option value="">Choose a business contact</option>
              {contacts.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} · {c.company}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Related opportunity">
            <select
              value={form.job_id}
              onChange={(e) => setForm({ ...form, job_id: e.target.value })}
            >
              <option value="">General introduction</option>
              {jobs.data?.items.map((j: Row) => (
                <option key={j.id} value={j.id}>
                  {j.title} · {j.company}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Send using">
            <select
              value={form.provider}
              onChange={(e) => setForm({ ...form, provider: e.target.value })}
            >
              <option value="smtp">SMTP</option>
              <option value="gmail">Gmail OAuth</option>
              <option value="outlook">Outlook OAuth</option>
            </select>
          </Field>
          <Field label="Start with a template" full>
            <select
              value={form.template_id}
              onChange={(e) =>
                setForm({ ...form, template_id: e.target.value })
              }
            >
              <option value="">Write my own</option>
              {templates.data?.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        {!form.template_id ? (
          <>
            <Field label="Subject">
              <input
                required
                value={form.subject}
                onChange={(e) => setForm({ ...form, subject: e.target.value })}
              />
            </Field>
            <Field label="Message">
              <textarea
                required
                rows={8}
                value={form.body}
                onChange={(e) => setForm({ ...form, body: e.target.value })}
              />
            </Field>
          </>
        ) : (
          <div className="info-strip compact">
            <FileText size={18} />
            <span>
              Template variables will be filled with your profile, contact, and
              job details. You can edit the draft before sending.
            </span>
          </div>
        )}
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={busy}>
            <Mail size={16} /> Create draft
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function EmailPreview({
  email,
  onClose,
  onSaved,
}: {
  email: Row;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [subject, setSubject] = useState(email.subject);
  const [body, setBody] = useState(email.body);
  const [when, setWhen] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const { act, busy } = useAction();
  return (
    <Modal
      title={
        email.status === "DRAFT" ? "Review your message" : "Message details"
      }
      onClose={onClose}
      wide
    >
      <div className="email-preview-meta">
        <span>
          To <strong>{email.recipient}</strong>
        </span>
        <Badge>{email.status}</Badge>
      </div>
      <div className="stack">
        <Field label="Subject">
          <input
            readOnly={email.status !== "DRAFT"}
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
          />
        </Field>
        <Field label="Message">
          <textarea
            readOnly={email.status !== "DRAFT"}
            rows={10}
            value={body}
            onChange={(e) => setBody(e.target.value)}
          />
        </Field>
        {email.error && <div className="warning-note">{email.error}</div>}
        {email.status === "DRAFT" && (
          <>
            <Field
              label="Schedule for (optional)"
              hint="Times use your browser’s local timezone."
            >
              <input
                type="datetime-local"
                value={when}
                onChange={(e) => setWhen(e.target.value)}
              />
            </Field>
            <label className="checkbox-line authorization">
              <input
                type="checkbox"
                checked={authorized}
                onChange={(e) => setAuthorized(e.target.checked)}
              />
              I reviewed this message and authorize sending it to this business
              contact.
            </label>
            <div className="form-actions">
              <Button
                variant="secondary"
                busy={busy}
                onClick={() =>
                  act(async () => {
                    await send(
                      "/emails/" + email.id,
                      { subject, body },
                      "PATCH",
                    );
                    onSaved();
                    onClose();
                  }, "Draft saved")
                }
              >
                Save draft
              </Button>
              <Button
                disabled={!authorized}
                busy={busy}
                onClick={() =>
                  act(
                    async () => {
                      await send(
                        "/emails/" + email.id,
                        { subject, body },
                        "PATCH",
                      );
                      await send(`/emails/${email.id}/send`, {
                        authorized: true,
                        scheduled_at: when
                          ? new Date(when).toISOString()
                          : null,
                      });
                      onSaved();
                      onClose();
                    },
                    when ? "Email scheduled" : "Email queued for sending",
                  )
                }
              >
                <Send size={16} />
                {when ? "Authorize & schedule" : "Authorize & send"}
              </Button>
            </div>
          </>
        )}
        {email.provider_id && (
          <p className="field-note">
            Message reference: {email.provider_id}. “Sent” means accepted by the
            email provider; delivery and opening are not verified.
          </p>
        )}
      </div>
    </Modal>
  );
}

export function Emails() {
  const query = useQuery<Row[]>("/emails");
  const [compose, setCompose] = useState(false);
  const [preview, setPreview] = useState<Row | null>(null);
  const [filter, setFilter] = useState("All");
  const { act, busy } = useAction();
  const rows = query.data?.filter(
    (e) => filter === "All" || e.status === filter.toUpperCase(),
  );
  return (
    <>
      <PageHeader
        eyebrow="MAKE EVERY CONVERSATION COUNT"
        title="A more personal way to reach out."
        description="Prepare, review, and send messages that sound like you."
      >
        <Link className="button secondary" to="/email-templates">
          <FileText size={16} /> Templates
        </Link>
        <Button onClick={() => setCompose(true)}>
          <Plus size={16} /> Compose email
        </Button>
      </PageHeader>
      <div className="outreach-stats">
        {[
          { label: "Ready to review", status: "DRAFT", icon: Mail },
          { label: "Scheduled", status: "SCHEDULED", icon: CalendarClock },
          { label: "Sent", status: "SENT", icon: CheckCircle2 },
        ].map(({ label, status, icon: Icon }) => (
          <div key={status}>
            <Icon size={20} />
            <strong>
              {query.data?.filter((e) => e.status === status).length || 0}
            </strong>
            <span>{label}</span>
          </div>
        ))}
      </div>
      <div className="tabs">
        {["All", "Draft", "Scheduled", "Sent", "Failed"].map((tab) => (
          <button
            key={tab}
            className={filter === tab ? "active" : ""}
            onClick={() => setFilter(tab)}
          >
            {tab}
          </button>
        ))}
      </div>
      <Panel>
        <LoadState {...query} retry={query.reload}>
          {rows?.length ? (
            <div className="email-list">
              {rows.map((email) => (
                <article key={email.id}>
                  <div className="email-icon">
                    <Mail size={19} />
                  </div>
                  <button
                    className="email-subject"
                    onClick={() => setPreview(email)}
                  >
                    <strong>{email.subject}</strong>
                    <span>To {email.recipient}</span>
                    <p>
                      {email.body.slice(0, 110)}
                      {email.body.length > 110 ? "…" : ""}
                    </p>
                  </button>
                  <div className="email-meta">
                    <Badge>{email.status}</Badge>
                    <small>
                      {date(
                        email.scheduled_at || email.sent_at || email.created_at,
                        true,
                      )}
                    </small>
                  </div>
                  <div className="row-actions">
                    <button
                      className="icon-button"
                      aria-label={"Preview " + email.subject}
                      onClick={() => setPreview(email)}
                    >
                      <Eye size={17} />
                    </button>
                    {["DRAFT", "QUEUED", "SCHEDULED"].includes(
                      email.status,
                    ) && (
                      <button
                        className="icon-button"
                        aria-label="Cancel email"
                        disabled={busy}
                        onClick={() =>
                          act(async () => {
                            await send(`/emails/${email.id}/cancel`);
                            query.reload();
                          }, "Email cancelled")
                        }
                      >
                        <X size={17} />
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Empty
              title="Your next conversation is a draft away."
              text="Add a business contact, choose a template, and write a thoughtful introduction."
            >
              <Button variant="secondary" onClick={() => setCompose(true)}>
                Write your first email <ArrowRight size={16} />
              </Button>
            </Empty>
          )}
        </LoadState>
      </Panel>
      {compose && (
        <Compose onClose={() => setCompose(false)} onSaved={query.reload} />
      )}
      {preview && (
        <EmailPreview
          email={preview}
          onClose={() => setPreview(null)}
          onSaved={query.reload}
        />
      )}
    </>
  );
}
