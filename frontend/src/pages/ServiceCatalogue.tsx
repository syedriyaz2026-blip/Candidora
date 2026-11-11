import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Layers, RefreshCw, Search } from "lucide-react";
import { date, send, withQuery } from "../api";
import { Badge, Button, Empty, Field, LoadState, PageHeader, Panel, useApp, useQuery } from "../ui";

type Availability = {
  status: "PARTIAL_UI" | "API_ONLY" | "CATALOGUE_ONLY";
  summary: string;
  gap: string;
  screens: { label: string; path: string }[];
};
type Service = {
  id: string;
  slug: string;
  module_code: string;
  name: string;
  description: string;
  features: string[];
  deliverables: string[];
  eligibility: string[];
  target_customers: string[];
  pricing_model: string;
  subscription_plans: string[];
  required_documents: string[];
  required_workflows: string[];
  activation_notice: string;
  activation_input_schema: { properties?: { region?: { description?: string; minLength?: number; maxLength?: number; pattern?: string } } };
  availability: Availability;
  relationships?: Relationship[];
  relationship_notice?: string;
};
type Relationship = {
  relationship_type: string;
  direction: "INBOUND" | "OUTBOUND";
  semantics: string;
  operational_integration_verified: boolean;
  service: Service;
};
type Entitlement = {
  id: string;
  service_id: string;
  service_name: string;
  service_slug: string | null;
  status: string;
  effective_status: string;
  config: { region?: string };
  activated_at: string;
  expires_at: string | null;
};
type Entitlements = {
  subscriber_type: string;
  subscriber_id: string;
  subscription_status: string;
  subscription_current: boolean;
  can_activate: boolean;
  activation_blocker: string | null;
  items: Entitlement[];
};
type Listing = { items: Service[]; total: number; relationship_notice?: string };

const BASE = "/service-catalog";
const availabilityLabels = {
  PARTIAL_UI: "Some operational screens available",
  API_ONLY: "APIs available · operational UI missing",
  CATALOGUE_ONLY: "Catalogue only",
};

function DefinitionList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return <div><h3>{title}</h3><ul>{items.map((item) => <li key={item}>{item}</li>)}</ul></div>;
}

function Activation({ service, entitlements, reload }: {
  service: Service;
  entitlements: Entitlements | null;
  reload: () => void;
}) {
  const { user } = useApp();
  const [region, setRegion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<(Entitlement & { idempotent: boolean }) | null>(null);
  const lock = useRef(false);
  const existing = entitlements?.items.find((item) => item.service_id === service.id);
  const active = (existing || result)?.effective_status === "ACTIVE";
  const regionInput = service.activation_input_schema.properties?.region;

  return <Panel title="Service entitlement" subtitle={service.activation_notice}>
    {!user.id ? <p><Link className="text-link" to="/login">Sign in</Link> to view your subscriber and activate an entitlement.</p> : <>
      {entitlements && <p>Subscriber: <strong>{entitlements.subscriber_type}</strong> · {entitlements.subscriber_id}</p>}
      {existing && <p>Entitlement status: <Badge>{existing.effective_status}</Badge> · Valid until {date(existing.expires_at, true)}</p>}
      {entitlements?.activation_blocker && <p role="status">{entitlements.activation_blocker}</p>}
      {!entitlements && <p className="muted">Load your entitlement status before activating.</p>}
      <form className="form-grid compact-grid" onSubmit={async (event) => {
        event.preventDefault();
        if (lock.current || !entitlements?.can_activate || active) return;
        lock.current = true;
        setBusy(true);
        setError("");
        setResult(null);
        try {
          const response = await send<Entitlement & { idempotent: boolean }>(`${BASE}/${encodeURIComponent(service.id)}/activate`, region ? { region: region.toUpperCase() } : {});
          setResult(response);
          reload();
        } catch (failure) {
          setError(failure instanceof Error ? failure.message : "Activation failed. Please retry.");
        } finally {
          lock.current = false;
          setBusy(false);
        }
      }}>
        {regionInput && <Field label="Region preference (optional)" hint={regionInput.description}>
          <input value={region} onChange={(event) => setRegion(event.target.value.toUpperCase())}
            minLength={2} maxLength={2} pattern="[A-Za-z]{2}" placeholder="IN"
            autoComplete="off" disabled={busy || active || !entitlements?.can_activate} />
        </Field>}
        <div className="form-actions"><Button type="submit" busy={busy} disabled={!entitlements?.can_activate || active}>
          {active ? "Entitlement active" : existing ? "Reactivate entitlement" : "Activate entitlement"}
        </Button></div>
      </form>
      {error && <p className="form-error" role="alert">{error}</p>}
      {result && <p role="status">{result.idempotent ? "Entitlement was already active." : "Entitlement activated."} Status: {result.effective_status}. Region: {result.config.region || "Not specified"}.</p>}
    </>}
  </Panel>;
}

function ServiceDetails({ service, entitlements, reload }: {
  service: Service;
  entitlements: Entitlements | null;
  reload: () => void;
}) {
  const related = [...new Map((service.relationships || [])
    .filter((edge) => edge.relationship_type === "CONNECTED_TO")
    .map((edge) => [edge.service.id, edge.service])).values()];
  const dependencies = (service.relationships || []).filter((edge) => edge.relationship_type === "DEPENDS_ON");
  return <>
    <PageHeader eyebrow={service.module_code} title={service.name} description={service.description} />
    <Panel title="Available today" subtitle="Existing screens cover only the capabilities described below. Access is checked by each workspace.">
      <Badge tone="neutral">{availabilityLabels[service.availability.status]}</Badge>
      <p>{service.availability.summary}</p>
      <p className="muted">Remaining scope: {service.availability.gap}</p>
      <div className="inline-actions">{service.availability.screens.map((screen) => <Link key={screen.label} className="text-link" to={screen.path}>{screen.label}</Link>)}</div>
    </Panel>
    <Activation key={service.id} service={service} entitlements={entitlements} reload={reload} />
    <Panel title="Catalogue definition" subtitle="These are declared service requirements and planned capabilities. Activation records an entitlement; delivery and approvals remain separate.">
      <p><strong>Target customers:</strong> {service.target_customers.join(", ") || "Not specified"}</p>
      <p><strong>Pricing model:</strong> {service.pricing_model.replaceAll("_", " ").toLowerCase()}. No price or payment is quoted by activation.</p>
      {!!service.subscription_plans.length && <p><strong>Declared plan references:</strong> {service.subscription_plans.join(", ")}. Activation eligibility uses your current subscription.</p>}
      <DefinitionList title="Declared features" items={service.features} />
      <DefinitionList title="Declared deliverables" items={service.deliverables} />
      <DefinitionList title="Declared eligibility" items={service.eligibility} />
      <DefinitionList title="Declared documents" items={service.required_documents} />
      <DefinitionList title="Declared workflows" items={service.required_workflows} />
    </Panel>
    <Panel title="Catalogue relationships" subtitle={service.relationship_notice || "Discovery links and declared dependencies do not verify operational integration or provider availability."}>
      <h3>Declared dependencies</h3>
      {dependencies.length ? <ul>{dependencies.map((edge) => <li key={`${edge.direction}-${edge.service.id}`}>
        {edge.direction === "OUTBOUND" ? "Declares a dependency on " : "Declared as a dependency by "}
        <Link className="text-link" to={`${BASE}/${edge.service.slug}`}>{edge.service.name}</Link>
      </li>)}</ul> : <p className="muted">No public module dependencies declared.</p>}
      <h3>Related catalogue services ({related.length})</h3>
      {related.length ? <ul>{related.map((item) => <li key={item.id}><Link className="text-link" to={`${BASE}/${item.slug}`}>{item.name}</Link></li>)}</ul> : <p className="muted">No public related services.</p>}
    </Panel>
  </>;
}

export function ServiceCatalogue() {
  const { user } = useApp();
  // Reset private state when the authenticated account or tenant changes.
  return <CatalogueWorkspace key={`${user.id}:${user.organization_id || ""}`} />;
}

function CatalogueWorkspace() {
  const { user } = useApp();
  const { slug } = useParams<{ slug: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState(searchParams.get("q") || "");
  const [module, setModule] = useState(searchParams.get("module") || "");
  useEffect(() => {
    setSearch(searchParams.get("q") || "");
    setModule(searchParams.get("module") || "");
  }, [searchParams]);
  const catalogue = useQuery<Listing>(slug ? "" : withQuery(BASE, { q: searchParams.get("q"), module: searchParams.get("module") }));
  const categories = useQuery<Listing>(slug ? "" : `${BASE}/categories`);
  const detail = useQuery<Service>(slug ? `${BASE}/${encodeURIComponent(slug)}` : "");
  const entitlements = useQuery<Entitlements>(user.id ? `${BASE}/me/entitlements` : "");
  const privateData = !entitlements.loading && !entitlements.error ? entitlements.data : null;
  return <>
    {slug ? <>
      <Link className="text-link" to={BASE}><ArrowLeft size={16} /> All services</Link>
      <LoadState loading={detail.loading} error={detail.error} retry={detail.reload}>
        {detail.data && detail.data.slug === slug && <ServiceDetails service={detail.data} entitlements={privateData} reload={entitlements.reload} />}
      </LoadState>
    </> : <>
      <PageHeader eyebrow="SERVICE DISCOVERY" title="Service catalogue" description="Explore service definitions, see available operational screens, and manage your subscriber entitlements.">
        <Button variant="secondary" onClick={() => { catalogue.reload(); categories.reload(); entitlements.reload(); }}><RefreshCw size={16} /> Refresh</Button>
      </PageHeader>
      <Panel title="Find a service">
        <form className="form-grid compact-grid" onSubmit={(event) => {
          event.preventDefault();
          const params = new URLSearchParams();
          if (search.trim()) params.set("q", search.trim());
          if (module) params.set("module", module);
          setSearchParams(params);
        }}>
          <Field label="Search services"><input maxLength={160} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Payroll, recruitment, compliance…" /></Field>
          <Field label="Module"><select value={module} onChange={(event) => setModule(event.target.value)}>
            <option value="">All modules</option>
            {categories.data?.items.map((item) => <option key={item.id} value={item.module_code}>{item.module_code} · {item.name}</option>)}
          </select></Field>
          <div className="form-actions"><Button type="submit"><Search size={16} /> Search</Button><Button variant="ghost" onClick={() => { setSearch(""); setModule(""); setSearchParams({}); }}>Clear filters</Button></div>
        </form>
        {categories.error && <p className="form-error" role="alert">Module filters: {categories.error} <Button variant="ghost" onClick={categories.reload}>Retry filters</Button></p>}
      </Panel>
      <LoadState loading={catalogue.loading} error={catalogue.error} retry={catalogue.reload}>
        {catalogue.data?.items.length ? <Panel title={`${catalogue.data.total} services`} subtitle={catalogue.data.relationship_notice}>
          <div className="stack-list">{catalogue.data.items.map((service) => <article className="list-row" key={service.id}>
            <div><span className="eyebrow">{service.module_code}</span><h3><Link className="text-link" to={`${BASE}/${service.slug}`}><Layers size={16} />{service.name}</Link></h3><p>{service.description}</p><small>{service.availability.summary}</small></div>
            <Badge tone="neutral">{availabilityLabels[service.availability.status]}</Badge>
          </article>)}</div>
        </Panel> : <Empty title="No services found" text="Try another search or clear the filters. A new installation may need its catalogue seeded." />}
      </LoadState>
    </>}
    {user.id && <Panel title="Your service entitlements" subtitle="Status reflects this subscriber's subscription, service availability and entitlement expiry.">
      <LoadState loading={entitlements.loading} error={entitlements.error} retry={entitlements.reload}>
        {privateData && <>
          <p>Subscriber: <strong>{privateData.subscriber_type}</strong> · {privateData.subscriber_id}. Subscription: {privateData.subscription_status}{privateData.subscription_current ? " (current)" : " (not current)"}.</p>
          {privateData.activation_blocker && <p className="muted">{privateData.activation_blocker}</p>}
          {privateData.items.length ? <div className="table-wrap"><table><thead><tr><th>Service</th><th>Effective status</th><th>Recorded status</th><th>Region</th><th>Activated</th><th>Expires</th></tr></thead><tbody>
            {privateData.items.map((item) => <tr key={item.id}><td>{item.service_slug ? <Link className="text-link" to={`${BASE}/${item.service_slug}`}>{item.service_name}</Link> : item.service_name}</td><td><Badge>{item.effective_status}</Badge></td><td>{item.status}</td><td>{item.config.region || "—"}</td><td>{date(item.activated_at, true)}</td><td>{date(item.expires_at, true)}</td></tr>)}
          </tbody></table></div> : <Empty title="No service entitlements" text="Open a service to review its scope and activation requirements." />}
        </>}
      </LoadState>
    </Panel>}
  </>;
}
