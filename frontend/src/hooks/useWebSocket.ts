import { useCallback, useEffect, useRef, useState } from "react";
import io from "socket.io-client";
import { send } from "../api";

type RealtimeEvent = {
  event_type: string;
  aggregate_id?: string;
  aggregate_type?: string;
  payload?: Record<string, unknown>;
  timestamp?: string;
  version?: number;
};

type TicketResponse = {
  ticket: string;
  expires_in_seconds: number;
};

function createRealtimeSocket() {
  return io(window.location.origin, {
    path: "/ws/socket.io",
    autoConnect: false,
    auth: (callback: (data: { token: string }) => void) => {
      send<TicketResponse>("/auth/websocket-ticket")
        .then(({ ticket }) => callback({ token: ticket }))
        .catch(() => callback({ token: "" }));
    },
    transports: ["websocket", "polling"],
    reconnection: true,
    reconnectionAttempts: 5,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 5000,
    timeout: 10000,
  });
}

export function useWebSocket() {
  const socketRef = useRef<ReturnType<typeof io> | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [connectionError, setConnectionError] = useState<Error | null>(null);

  const connect = useCallback(() => {
    if (socketRef.current) {
      if (!socketRef.current.connected) socketRef.current.connect();
      return;
    }

    const socket = createRealtimeSocket();
    socketRef.current = socket;
    socket.on("connect", () => {
      setIsConnected(true);
      setConnectionError(null);
    });
    socket.on("disconnect", () => setIsConnected(false));
    socket.on("connect_error", (error: Error) => {
      setIsConnected(false);
      setConnectionError(error);
    });
    socket.on("event", (event: RealtimeEvent) => {
      window.dispatchEvent(new CustomEvent("websocket:event", { detail: event }));
      if (event.event_type === "notification.created") {
        window.dispatchEvent(new CustomEvent("websocket:notification", { detail: event }));
      }
    });
    socket.on("typing", (data: unknown) => {
      window.dispatchEvent(new CustomEvent("websocket:typing", { detail: data }));
    });
    socket.on("typing_stop", (data: unknown) => {
      window.dispatchEvent(new CustomEvent("websocket:typing_stop", { detail: data }));
    });
    socket.connect();
  }, []);

  const disconnect = useCallback(() => {
    socketRef.current?.disconnect();
    socketRef.current = null;
    setIsConnected(false);
  }, []);

  const emit = useCallback((event: string, data: unknown) => {
    socketRef.current?.emit(event, data);
  }, []);
  const joinRoom = useCallback((room: string) => emit("join_room", { room }), [emit]);
  const leaveRoom = useCallback((room: string) => emit("leave_room", { room }), [emit]);
  const startTyping = useCallback((room: string) => emit("typing_start", { room }), [emit]);
  const stopTyping = useCallback((room: string) => emit("typing_stop", { room }), [emit]);
  const adminBroadcast = useCallback(
    (message: string, room?: string, eventType = "admin.message") => {
      emit("admin_broadcast", { message, room: room || "all", event_type: eventType });
    },
    [emit],
  );

  useEffect(() => {
    connect();
    return () => {
      socketRef.current?.disconnect();
      socketRef.current = null;
    };
  }, [connect]);

  return {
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

function useRealtimeSubscription(
  matches: (event: RealtimeEvent) => boolean,
  handler: (event: RealtimeEvent) => void,
  room?: string,
) {
  const handlerRef = useRef(handler);
  const matchesRef = useRef(matches);
  const [isConnected, setIsConnected] = useState(false);
  const [connectionError, setConnectionError] = useState<Error | null>(null);

  useEffect(() => {
    handlerRef.current = handler;
    matchesRef.current = matches;
  }, [handler, matches]);

  useEffect(() => {
    const socket = createRealtimeSocket();
    socket.on("connect", () => {
      setIsConnected(true);
      setConnectionError(null);
      if (room) socket.emit("join_room", { room });
    });
    socket.on("disconnect", () => setIsConnected(false));
    socket.on("connect_error", (error: Error) => {
      setIsConnected(false);
      setConnectionError(error);
    });
    socket.on("event", (event: RealtimeEvent) => {
      if (matchesRef.current(event)) handlerRef.current(event);
    });
    socket.connect();

    return () => {
      if (room && socket.connected) socket.emit("leave_room", { room });
      socket.disconnect();
    };
  }, [room]);

  return { isConnected, connectionError };
}

export function useRealtimeEvent(eventType: string, handler: (event: RealtimeEvent) => void) {
  return useRealtimeSubscription((event) => event.event_type === eventType, handler);
}

export function useJobUpdates(jobId: string, handler: (event: RealtimeEvent) => void) {
  return useRealtimeSubscription(
    (event) => event.aggregate_id === jobId && event.event_type.startsWith("job."),
    handler,
    `job:${jobId}`,
  );
}

export function useApplicationUpdates(applicationId: string, handler: (event: RealtimeEvent) => void) {
  return useRealtimeSubscription(
    (event) => event.aggregate_id === applicationId && event.event_type.startsWith("application."),
    handler,
    `application:${applicationId}`,
  );
}

export function useNotifications(handler: (event: RealtimeEvent) => void) {
  return useRealtimeEvent("notification.created", handler);
}

export function useMessages(threadId: string, handler: (event: RealtimeEvent) => void) {
  return useRealtimeSubscription(
    (event) => event.aggregate_id === threadId && event.event_type === "message.created",
    handler,
    `thread:${threadId}`,
  );
}

export function useAdminAlerts(handler: (event: RealtimeEvent) => void) {
  return useRealtimeEvent("system.alert", handler);
}
