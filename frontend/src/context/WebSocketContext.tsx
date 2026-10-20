import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

interface WebSocketContextValue {
  isConnected: boolean;
  connectionError: Error | null;
  connect: () => void;
  disconnect: () => void;
  emit: (event: string, data: any) => void;
  joinRoom: (room: string) => void;
  leaveRoom: (room: string) => void;
  startTyping: (room: string) => void;
  stopTyping: (room: string) => void;
  adminBroadcast: (message: string, room?: string, eventType?: string) => void;
}

const WebSocketContext = createContext<WebSocketContextValue | null>(null);

export function WebSocketProvider({ children }: { children: ReactNode }) {
  const [isConnected] = useState(false);
  const [connectionError] = useState<Error | null>(null);
  const [notificationPermission, setNotificationPermission] = useState<NotificationPermission>("default");

  const connect = () => {
    console.log("[WebSocketProvider] Connecting...");
  };

  const disconnect = () => {
    console.log("[WebSocketProvider] Disconnecting...");
  };

  const emit = (_event: string, _data: any) => {
    // Emit event
  };

  const joinRoom = (_room: string) => {
    // Join room
  };

  const leaveRoom = (_room: string) => {
    // Leave room
  };

  const startTyping = (_room: string) => {
    // Start typing
  };

  const stopTyping = (_room: string) => {
    // Stop typing
  };

  const adminBroadcast = (_message: string, _room?: string, _eventType?: string) => {
    // Admin broadcast
  };

  useEffect(() => {
    if ("Notification" in window) {
      const permission = Notification.permission;
      setNotificationPermission(permission);
      if (permission === "default") {
        Notification.requestPermission().then(setNotificationPermission);
      }
    }
  }, []);

  useEffect(() => {
    const handleNotification = (event: CustomEvent) => {
      if (notificationPermission === "granted" && document.hidden) {
        new Notification(event.detail.payload?.title || "New notification", {
          body: event.detail.payload?.body || "You have a new update",
          icon: "/favicon.ico",
        });
      }
    };

    window.addEventListener("websocket:notification", handleNotification as EventListener);
    return () => window.removeEventListener("websocket:notification", handleNotification as EventListener);
  }, [notificationPermission]);

  const value = {
    isConnected,
    connectionError,
    connect,
    disconnect,
    emit,
    joinRoom,
    leaveRoom,
    startTyping,
    stopTyping,
    adminBroadcast,
  };

  return (
    <WebSocketContext.Provider value={value}>
      {children}
    </WebSocketContext.Provider>
  );
}

export function useWebSocketContext() {
  const context = useContext(WebSocketContext);
  if (!context) {
    throw new Error("useWebSocketContext must be used within a WebSocketProvider");
  }
  return context;
}