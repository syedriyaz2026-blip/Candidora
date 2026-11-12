import {
  Badge,
  Button,
  LoadState,
  Modal,
  PageHeader,
  Panel,
  useAction,
  useQuery,
} from "../ui";
import { billingApi, send } from "../api";
import { useEffect, useState } from "react";
import { date } from "../api";

type SubscriberType = "organization" | "agency" | "user";

type BillingPlan = {
  id: string;
  display_name: string;
  price_monthly: number;
  currency?: string;
  target_entity_type: SubscriberType;
  features?: Record<string, boolean>;
};

type SubscriptionStatus = {
  has_subscription: boolean;
  subscriber_type: SubscriberType;
  status: string;
  current_period_end?: string | null;
  cancel_at_period_end?: boolean;
  can_manage?: boolean;
  plan?: BillingPlan | null;
};

function formatPrice(amount: number, currency = "INR") {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(amount);
}

export function Billing() {
  const subscriptionQuery = useQuery<SubscriptionStatus>("/billing/subscription");
  const subscriberType = subscriptionQuery.data?.subscriber_type;
  const canManage = subscriptionQuery.data?.can_manage === true
    && !subscriptionQuery.loading && !subscriptionQuery.error;
  const [invoicePage, setInvoicePage] = useState(1);
  const [selectedInvoice, setSelectedInvoice] = useState<any>(null);
  useEffect(() => {
    if (!canManage) {
      setSelectedInvoice(null);
      setInvoicePage(1);
    }
  }, [canManage]);
  const invoices = useQuery<{ items: any[]; total: number }>(canManage ? `/billing/invoices?page=${invoicePage}&page_size=20` : "");
  const usage = useQuery<{ usage: Record<string, { used: number; limit: number }>; limits?: Record<string, number> }>("/billing/usage");
  const plansQuery = useQuery<BillingPlan[]>(
    subscriberType ? `/billing/plans?entity_type=${encodeURIComponent(subscriberType)}` : "",
  );
  const { act, busy } = useAction();

  const handleSubscribe = async (planId: string, billingCycle = "monthly") => {
    if (!canManage) return;
    await act(async () => {
      if (subscriptionQuery.data?.has_subscription) {
        await send("/billing/subscription/change-plan", { new_plan_id: planId, prorate: true });
      } else {
        await billingApi.createSubscription(planId, billingCycle);
      }
      subscriptionQuery.reload();
      plansQuery.reload();
      usage.reload();
    }, "Subscription updated");
  };

  const subscription = subscriptionQuery.data?.has_subscription ? subscriptionQuery.data : null;
  const plans = plansQuery.data || [];
  const currentPlan = subscription?.plan;
  const isActive = subscription?.status === "ACTIVE" || subscription?.status === "TRIAL";

  return (
    <div>
      <PageHeader
        eyebrow="BILLING & SUBSCRIPTION"
        title="Manage your plan and billing."
        description="Upgrade, downgrade, or cancel your subscription at any time."
      >
        {subscription && (
          <Badge tone={isActive ? "success" : "danger"}>
            {subscription.status}
          </Badge>
        )}
        {!subscription && <Badge tone="warning">No active subscription</Badge>}
      </PageHeader>

      <div className="detail-grid">
        <Panel
          title={subscription ? "Current Plan" : "Choose a Plan"}
          subtitle={subscription
            ? `${currentPlan?.display_name} · ${formatPrice(currentPlan?.price_monthly || 0, currentPlan?.currency)}/month · ${subscription.cancel_at_period_end ? "Ends" : "Renews"} ${date(subscription.current_period_end)}`
            : "Select a plan to get started"}
        >
          <LoadState
            loading={subscriptionQuery.loading || plansQuery.loading}
            error={subscriptionQuery.error || plansQuery.error}
            retry={() => {
              subscriptionQuery.reload();
              plansQuery.reload();
            }}
          >
          {subscription && currentPlan ? (
            <div>
              <h3>{currentPlan.display_name}</h3>
              <div>Price: {formatPrice(currentPlan.price_monthly, currentPlan.currency)}/month</div>
              <ul>
                {Object.entries(currentPlan.features || {}).map(([key, enabled]) => (
                  <li key={key} style={{ color: enabled ? "var(--success)" : "var(--muted)" }}>
                    {key.replace(/_/g, " ")}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
            <div>
              {plans
                .filter((plan) => plan.target_entity_type === subscriberType && plan.id !== currentPlan?.id)
                .map((plan) => (
                  <div key={plan.id}>
                    <h4>{plan.display_name}</h4>
                    <div>Price: {formatPrice(plan.price_monthly, plan.currency)}/month</div>
                    {plan.price_monthly === 0 ? (
                      <Button onClick={() => handleSubscribe(plan.id)} busy={busy} disabled={!canManage}>
                        {subscription ? "Switch to this plan" : "Start Free"}
                      </Button>
                    ) : (
                      <Button variant="secondary" disabled title="A verified payment provider has not been configured.">
                        Paid checkout unavailable
                      </Button>
                    )}
                  </div>
                ))}
              {!plans.length && !subscription && <p className="muted">No subscription plans are currently available.</p>}
              {!canManage && <p className="muted">Your account administrator manages this subscription.</p>}
            </div>
          </LoadState>
        </Panel>
        {subscription && isActive && canManage && <Panel title="Subscription renewal" subtitle={subscription.cancel_at_period_end ? `Cancellation is scheduled for ${date(subscription.current_period_end)}.` : "Cancel renewal while keeping access until the end of the current billing period."}><Button variant="secondary" busy={busy} disabled={subscription.cancel_at_period_end} onClick={() => {
          if (!canManage) return;
          if (!window.confirm("Cancel this subscription at the end of the current billing period?")) return;
          void act(async () => { await send("/billing/subscription/cancel", { immediate: false }); subscriptionQuery.reload(); }, "Cancellation scheduled");
        }}>{subscription.cancel_at_period_end ? "Cancellation scheduled" : "Cancel renewal"}</Button></Panel>}
        <Panel title="Usage"><LoadState loading={usage.loading} error={usage.error} retry={usage.reload}>{Object.keys(usage.data?.usage || {}).length ? <div className="status-list">{Object.entries(usage.data?.usage || {}).map(([metric, value]) => <div className="status-row" key={metric}><span>{metric.replaceAll("_", " ")}</span><strong>{value.used} / {value.limit}</strong></div>)}</div> : <p className="muted">No usage recorded for this subscription.</p>}</LoadState></Panel>
        {canManage && <Panel title="Invoices"><LoadState loading={invoices.loading} error={invoices.error} retry={invoices.reload}>{invoices.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Invoice</th><th>Issued</th><th>Status</th><th>Total</th><th>Details</th></tr></thead><tbody>{invoices.data.items.map(invoice => <tr key={invoice.id}><td>{invoice.invoice_number || invoice.id}</td><td>{date(invoice.issue_date)}</td><td><Badge>{invoice.status}</Badge></td><td>{formatPrice(invoice.total_amount ?? 0, invoice.currency)}</td><td><Button variant="ghost" onClick={() => setSelectedInvoice(invoice)}>View invoice</Button></td></tr>)}</tbody></table></div> : <p className="muted">No invoices yet.</p>}<div className="inline-actions"><Button variant="secondary" disabled={invoicePage <= 1} onClick={() => setInvoicePage(invoicePage - 1)}>Previous</Button><span>Page {invoicePage}</span><Button variant="secondary" disabled={invoicePage * 20 >= (invoices.data?.total || 0)} onClick={() => setInvoicePage(invoicePage + 1)}>Next</Button></div></LoadState></Panel>}
      </div>
      {canManage && selectedInvoice && <Modal title={`Invoice ${selectedInvoice.invoice_number}`} onClose={() => setSelectedInvoice(null)}>
        <Badge>{selectedInvoice.status}</Badge>
        <p>Issued {date(selectedInvoice.issue_date)} · Due {date(selectedInvoice.due_date)}</p>
        <p>Billing period: {date(selectedInvoice.period_start)} – {date(selectedInvoice.period_end)}</p>
        <div className="status-list">{(selectedInvoice.line_items || []).map((item: any, index: number) => <div className="status-row" key={index}><span>{item.description || item.name || "Subscription charge"}</span><strong>{formatPrice(item.amount || 0, selectedInvoice.currency)}</strong></div>)}<div className="status-row"><span>Subtotal</span><strong>{formatPrice(selectedInvoice.amount, selectedInvoice.currency)}</strong></div><div className="status-row"><span>Tax</span><strong>{formatPrice(selectedInvoice.tax_amount, selectedInvoice.currency)}</strong></div><div className="status-row"><span>Total</span><strong>{formatPrice(selectedInvoice.total_amount, selectedInvoice.currency)}</strong></div></div>
        {selectedInvoice.status === "PAID" && <p>Paid {date(selectedInvoice.paid_date)}</p>}
      </Modal>}
    </div>
  );
}
