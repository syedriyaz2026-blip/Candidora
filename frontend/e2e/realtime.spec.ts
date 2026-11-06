import { expect, test } from "@playwright/test";
import { io } from "socket.io-client";

test("real-time transport uses one-time tickets and rejects revoked sessions", async ({ request, baseURL }) => {
  const registration = await request.post("/api/auth/register", {
    data: {
      name: "Realtime Browser Test",
      email: `realtime-${Date.now()}@example.com`,
      password: "Realtime-browser-password-31415!",
    },
  });
  expect(registration.status(), await registration.text()).toBe(201);
  const session = await registration.json();
  const headers = { "X-CSRF-Token": session.csrf };
  const ticketResponse = await request.post("/api/auth/websocket-ticket", { headers });
  expect(ticketResponse.status(), await ticketResponse.text()).toBe(200);
  const { ticket } = await ticketResponse.json();
  const socket = io(baseURL!, {
    path: "/ws/socket.io",
    auth: { token: ticket },
    transports: ["websocket"],
    extraHeaders: { Origin: baseURL! },
    autoConnect: false,
    reconnection: false,
    timeout: 10000,
  });
  try {
    const connected = new Promise<{ user_id: string }>((resolve, reject) => {
      socket.once("connected", resolve);
      socket.once("connect_error", reject);
    });
    socket.connect();
    expect((await connected).user_id).toBe(session.user.id);
    const denied = await socket.timeout(5000).emitWithAck("join_room", { room: "application:someone-elses-application" });
    expect(denied.status).toBe("denied");

    const replay = io(baseURL!, {
      path: "/ws/socket.io",
      auth: { token: ticket },
      transports: ["websocket"],
      extraHeaders: { Origin: baseURL! },
      autoConnect: false,
      reconnection: false,
      timeout: 10000,
    });
    try {
      const rejected = new Promise<boolean>((resolve) => {
        replay.once("connect", () => resolve(false));
        replay.once("connect_error", () => resolve(true));
        replay.once("disconnect", () => resolve(true));
      });
      replay.connect();
      expect(await rejected).toBe(true);
    } finally {
      replay.disconnect();
    }

    const logout = await request.post("/api/auth/logout", { headers });
    expect(logout.status()).toBe(200);
    const disconnected = new Promise<void>((resolve) => socket.once("disconnect", () => resolve()));
    socket.emit("join_room", { room: "job:after-logout" });
    await disconnected;
    expect(socket.connected).toBe(false);
  } finally {
    socket.disconnect();
  }
});
