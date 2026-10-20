import {
  Badge,
  Button,
  PageHeader,
  Panel,
  useAction,
  useApp,
  useQuery,
} from "../ui";
import { billingApi } from "../api";
import { date } from "../api";

function formatPrice(amount: number, currency = "INR") {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(amount);
}

export function Billing() {
  const { toast } = useApp();
  const subscriptionQuery = useQuery("/billing/subscription");
  const plansQuery = useQuery("/billing/plans?entity_type=organization");
  const { act, busy } = useAction();

  const handleSubscribe = async (planId: string, billingCycle = "monthly") => {
    try {
      await act(async () => {
        await billingApi.createSubscription(planId, billingCycle);
        subscriptionQuery.reload();
        plansQuery.reload();
      }, "Subscription created successfully");
    } catch (err) {
      toast((err as Error).message, true);
    }
  };

  const subscription = subscriptionQuery.data;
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
                .filter((p: any) => p.target_entity_type === "organization" || p.target_entity_type === "user")
                .map((plan: any) => (
                  <div key={plan.id}>
                    <h4>{plan.display_name}</h4>
                    <div>Price: {formatPrice(plan.price_monthly)}/month</div>
                    <Button onClick={() => handleSubscribe(plan.id)} disabled={busy}>
                      {plan.price_monthly === 0 ? "Start Free" : "Subscribe"}
                    </Button>
                  </div>
                ))}
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
}