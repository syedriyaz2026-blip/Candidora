import { useEffect, useRef, useCallback } from "react";
import io from "socket.io-client";

export function useWebSocket() {
  const socketRef = useRef<any>(null);

  const connect = useCallback(() => {
    if (socketRef.current?.connected) return;

    const socket = io("/ws", {
      path: "/ws/socket.io",
      auth: { token: getCsrfToken() },
      transports: ["websocket", "polling"],
      reconnection: true,
      reconnectionAttempts: 5,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 5000,
      timeout: 10000,
    });

    socketRef.current = socket;

    socket.on("connect", () => {
      console.log("[WebSocket] Connected");
    });

    socket.on("disconnect", (reason: string) => {
      console.log("[WebSocket] Disconnected:", reason);
    });

    socket.on("connect_error", (error: Error) => {
      console.error("[WebSocket] Connection error:", error);
    });

    socket.on("reconnect_attempt", () => {
    });

    socket.on("reconnect", (attempt: number) => {
      console.log("[WebSocket] Reconnected after", attempt, "attempts");
    });

    socket.on("event", () => {
    });

    socket.on("connected", (data: any) => {
      console.log("[WebSocket] Session connected:", data);
    });

    socket.on("typing", (data: any) => {
      window.dispatchEvent(new CustomEvent("websocket:typing", { detail: data }));
    });

    socket.on("typing_stop", (data: any) => {
      window.dispatchEvent(new CustomEvent("websocket:typing_stop", { detail: data }));
    });

    socketRef.current = socket;
    socket.connect();
  }, []);

  const disconnect = useCallback(() => {
    if (socketRef.current) {
      socketRef.current.disconnect();
      socketRef.current = null;
    }
  }, []);

  const emit = useCallback((event: string, data: any) => {
    socketRef.current?.emit(event, data);
  }, []);

  const joinRoom = useCallback((room: string) => {
    socketRef.current?.emit("join_room", { room });
  }, []);

  const leaveRoom = useCallback((room: string) => {
    socketRef.current?.emit("leave_room", { room });
  }, []);

  const startTyping = useCallback((room: string) => {
    socketRef.current?.emit("typing_start", { room });
  }, []);

  const stopTyping = useCallback((room: string) => {
    socketRef.current?.emit("typing_stop", { room });
  }, []);

  const adminBroadcast = useCallback((message: string, room?: string, eventType = "admin.message") => {
    socketRef.current?.emit("admin_broadcast", { message, room: room || "all", event_type: eventType });
  }, []);

  useEffect(() => {
    connect();
    return () => {
      if (socketRef.current) {
        socketRef.current.disconnect();
        socketRef.current = null;
      }
    };
  }, []);

  return {
    isConnected: true,
    connectionError: null,
    connect,
    disconnect,
    emit,
    joinRoom,
    leaveRoom,
    startTyping,
    stopTyping,
    adminBroadcast,
  };
}

function getCsrfToken(): string {
  const match = document.cookie.match(/(?:^|; )jobagent_session=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export type RealtimeEventType =
  | "job.published"
  | "job.updated"
  | "job.closed"
  | "job.expired"
  | "application.submitted"
  | "application.status_changed"
  | "application.withdrawn"
  | "notification.created"
  | "message.created"
  | "typing"
  | "typing_stop"
  | "admin.message"
  | "system.alert";

export function useRealtimeEvent(
  eventType: string,
  handler: (event: any) => void
) {
  useEffect(() => {
    const socket = io("/ws", {
      path: "/ws/socket.io",
      auth: { token: getCsrfToken() },
      transports: ["websocket", "polling"],
      reconnection: true,
      reconnectionAttempts: 5,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 5000,
      timeout: 10000,
    });

    socket.on("event", (event: any) => {
      if (event.event_type === eventType) {
        handler(event);
      }
    });

    return () => {
      socket.disconnect();
    };
  }, [handler]);

  return { isConnected: true };
}

export function useJobUpdates(jobId: string, handler: (event: any) => void) {
  const eventType = `job:${jobId}`;
  return useRealtimeEvent(eventType, handler);
}

export function useApplicationUpdates(applicationId: string, handler: (event: any) => void) {
  const eventType = `application:${applicationId}`;
  return useRealtimeEvent(eventType, handler);
}

export function useNotifications(handler: (event: any) => void) {
  return useRealtimeEvent("notification.created", handler);
}

export function useMessages(threadId: string, handler: (event: any) => void) {
  const eventType = `thread:${threadId}`;
  return useRealtimeEvent(eventType, handler);
}

export function useAdminAlerts(handler: (event: any) => void) {
  return useRealtimeEvent("system.alert", handler);
}