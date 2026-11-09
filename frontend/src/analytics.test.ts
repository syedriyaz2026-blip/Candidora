import { beforeEach, describe, expect, it, vi } from "vitest";
import { getAnalyticsConsent, setAnalyticsConsent, trackMarketingEvent } from "./analytics";

describe("marketing analytics consent", () => {
  beforeEach(() => {
    window.localStorage?.clear();
    setAnalyticsConsent("denied");
  });

  it("does not emit events before consent", () => {
    const listener = vi.fn();
    window.addEventListener("candidora:marketing-event", listener);
    expect(trackMarketingEvent("marketing_page_view", { page: "/" })).toBe(false);
    expect(listener).not.toHaveBeenCalled();
    window.removeEventListener("candidora:marketing-event", listener);
  });

  it("emits only allowlisted, non-sensitive properties after consent", () => {
    setAnalyticsConsent("granted");
    const listener = vi.fn();
    window.addEventListener("candidora:marketing-event", listener);
    expect(trackMarketingEvent("job_search", { page: "/jobs", has_query: true, email: "private@example.test" })).toBe(true);
    const detail = listener.mock.calls[0][0].detail;
    expect(getAnalyticsConsent()).toBe("granted");
    expect(detail.properties).toEqual({ page: "/jobs", has_query: true });
    window.removeEventListener("candidora:marketing-event", listener);
  });
});
