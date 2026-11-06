import {
  Badge,
  Button,
  LoadState,
  PageHeader,
  Panel,
  useAction,
  useQuery,
} from "../ui";
import { billingApi } from "../api";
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
  const plansQuery = useQuery<BillingPlan[]>(
    subscriberType ? `/billing/plans?entity_type=${encodeURIComponent(subscriberType)}` : "",
  );
  const { act, busy } = useAction();

  const handleSubscribe = async (planId: string, billingCycle = "monthly") => {
    await act(async () => {
      await billingApi.createSubscription(planId, billingCycle);
      subscriptionQuery.reload();
      plansQuery.reload();
    }, "Subscription created successfully");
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
            ? `${currentPlan?.display_name} · ${formatPrice(currentPlan?.price_monthly || 0)}/month · Renews ${date(subscription.current_period_end)}`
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
              <div>Price: {formatPrice(currentPlan.price_monthly)}/month</div>
              <ul>
                {Object.entries(currentPlan.features || {}).map(([key, enabled]) => (
                  <li key={key} style={{ color: enabled ? "var(--success)" : "var(--muted)" }}>
                    {key.replace(/_/g, " ")}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div>
              {plans
                .filter((plan) => plan.target_entity_type === subscriberType)
                .map((plan) => (
                  <div key={plan.id}>
                    <h4>{plan.display_name}</h4>
                    <div>Price: {formatPrice(plan.price_monthly, plan.currency)}/month</div>
                    {plan.price_monthly === 0 ? (
                      <Button onClick={() => handleSubscribe(plan.id)} busy={busy}>
                        Start Free
                      </Button>
                    ) : (
                      <Button variant="secondary" disabled title="A verified payment provider has not been configured.">
                        Paid checkout unavailable
                      </Button>
                    )}
                  </div>
                ))}
              {!plans.length && <p className="muted">No subscription plans are currently available.</p>}
            </div>
          )}
          </LoadState>
        </Panel>
      </div>
    </div>
  );
}
