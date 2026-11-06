import { useState } from "react";
import { Badge, Button } from "../ui";

type BrowserNotificationState = NotificationPermission | "unsupported" | "error";

function currentState(): BrowserNotificationState {
  if (typeof window === "undefined" || typeof window.Notification === "undefined") {
    return "unsupported";
  }
  return window.Notification.permission;
}

export function BrowserNotificationControl() {
  const [state, setState] = useState<BrowserNotificationState>(currentState);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const requestPermission = async () => {
    if (typeof window.Notification === "undefined") {
      setState("unsupported");
      return;
    }
    setBusy(true);
    setError("");
    try {
      setState(await window.Notification.requestPermission());
    } catch (requestError) {
      setState("error");
      setError(requestError instanceof Error ? requestError.message : "The browser could not request notification permission.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="setting-row">
      <div>
        <strong>Browser alerts</strong>
        <p>
          Show live workspace updates on this device while Candidora is open. This does not enable background push delivery.
        </p>
        {state === "denied" && <p role="status">Blocked by this browser. Allow notifications in the site permissions to enable them.</p>}
        {state === "unsupported" && <p role="status">Browser notifications are not supported on this device.</p>}
        {state === "error" && <p role="alert">{error || "The browser could not request notification permission."}</p>}
      </div>
      {state === "granted" ? (
        <Badge tone="success">Enabled</Badge>
      ) : state === "denied" ? (
        <Badge tone="danger">Blocked</Badge>
      ) : state === "unsupported" ? (
        <Badge>Unavailable</Badge>
      ) : (
        <Button variant="secondary" busy={busy} onClick={requestPermission}>
          {state === "error" ? "Try again" : "Enable browser alerts"}
        </Button>
      )}
    </div>
  );
}
