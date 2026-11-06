import { createContext, useContext, useEffect, type ReactNode } from "react";
import { useWebSocket } from "../hooks/useWebSocket";

type WebSocketContextValue = ReturnType<typeof useWebSocket>;

const WebSocketContext = createContext<WebSocketContextValue | null>(null);

export function WebSocketProvider({ children }: { children: ReactNode }) {
  const realtime = useWebSocket();

  useEffect(() => {
    const handleNotification = (event: CustomEvent) => {
      if (typeof window.Notification !== "undefined" && window.Notification.permission === "granted" && document.hidden) {
        const payload = event.detail.payload || {};
        new window.Notification(payload.title || "New notification", {
          body: payload.body || "You have a new update",
          icon: "/favicon.ico",
        });
      }
    };

    window.addEventListener("websocket:notification", handleNotification as EventListener);
    return () => window.removeEventListener("websocket:notification", handleNotification as EventListener);
  }, []);

  return <WebSocketContext.Provider value={realtime}>{children}</WebSocketContext.Provider>;
}

export function useWebSocketContext() {
  const context = useContext(WebSocketContext);
  if (!context) {
    throw new Error("useWebSocketContext must be used within a WebSocketProvider");
  }
  return context;
}
