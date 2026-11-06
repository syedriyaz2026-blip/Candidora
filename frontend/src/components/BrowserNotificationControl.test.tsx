import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BrowserNotificationControl } from "./BrowserNotificationControl";

function notificationApi(permission: NotificationPermission, next: NotificationPermission) {
  return {
    permission,
    requestPermission: vi.fn().mockResolvedValue(next),
  };
}

afterEach(() => vi.unstubAllGlobals());

describe("browser notification permission", () => {
  it("requests permission only after the user clicks enable", async () => {
    const notification = notificationApi("default", "granted");
    vi.stubGlobal("Notification", notification);
    render(<BrowserNotificationControl />);

    expect(notification.requestPermission).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Enable browser alerts" }));

    expect(await screen.findByText(/^enabled$/i)).toBeInTheDocument();
    expect(notification.requestPermission).toHaveBeenCalledTimes(1);
  });

  it("reports a denied permission without offering a misleading retry", async () => {
    const notification = notificationApi("default", "denied");
    vi.stubGlobal("Notification", notification);
    render(<BrowserNotificationControl />);

    fireEvent.click(screen.getByRole("button", { name: "Enable browser alerts" }));

    expect(await screen.findByText(/^blocked$/i)).toBeInTheDocument();
    expect(notification.requestPermission).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status")).toHaveTextContent("Allow notifications in the site permissions");
    expect(screen.queryByRole("button", { name: "Enable browser alerts" })).not.toBeInTheDocument();
  });
});
