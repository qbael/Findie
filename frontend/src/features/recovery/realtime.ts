import type { Message } from "../../shared/lib/api";

export type RealtimeNotification =
  | { type: "message"; conversationId: string; itemId: string; senderUserId: string; message: Message }
  | { type: "claim_created"; claimId: string; itemId: string; claimantUserId: string }
  | { type: "claim_decided"; claimId: string; itemId: string; decision: "approved" | "rejected"; conversationId?: string | null }
  | { type: "item_returned" | "custody_changed"; itemId: string; claimId?: string | null };

type Subscriber = { event: (event: RealtimeNotification) => void; ready?: () => void };
const listeners = new Set<Subscriber>();
const delays = [0, 2000, 5000, 10000, 30000];
let socket: WebSocket | null = null;
let account: string | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
let heartbeat: ReturnType<typeof setInterval> | undefined;
let attempt = 0;
let ready = false;
let stopped = false;

function closeConnection() {
  clearTimeout(reconnectTimer);
  clearInterval(heartbeat);
  ready = false;
  const previous = socket;
  socket = null;
  if (previous) {
    previous.onclose = null;
    previous.close(1000);
  }
}

function connect() {
  if (!listeners.size || stopped) return;
  const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
  const current = new WebSocket(`${scheme}//${window.location.host}/api/ws`);
  socket = current;
  let lastSeen = Date.now();
  current.onmessage = ({ data }) => {
    if (socket !== current) return;
    let event: { type?: string };
    try { event = JSON.parse(data); } catch { return; }
    lastSeen = Date.now();
    if (event.type === "ready") {
      ready = true;
      attempt = 0;
      listeners.forEach((listener) => listener.ready?.());
    } else if (event.type === "ping") {
      if (current.readyState === WebSocket.OPEN) current.send(JSON.stringify({ type: "pong" }));
    } else if (["message", "claim_created", "claim_decided", "item_returned", "custody_changed"].includes(event.type ?? "")) {
      listeners.forEach((listener) => listener.event(event as RealtimeNotification));
    }
  };
  current.onopen = () => {
    clearInterval(heartbeat);
    heartbeat = setInterval(() => {
      if (Date.now() - lastSeen > 65000) current.close();
    }, 25000);
  };
  current.onclose = ({ code }) => {
    if (socket !== current) return;
    socket = null;
    ready = false;
    clearInterval(heartbeat);
    if ([1008, 4401, 4403].includes(code)) stopped = true;
    if (listeners.size && !stopped) {
      reconnectTimer = setTimeout(connect, delays[Math.min(attempt++, delays.length - 1)]);
    }
  };
  current.onerror = () => current.close();
}

export function subscribeRealtime(userId: string, event: Subscriber["event"], onReady?: () => void): () => void {
  if (account !== userId) {
    closeConnection();
    listeners.clear();
    account = userId;
    stopped = false;
    attempt = 0;
  }
  const subscriber = { event, ready: onReady };
  listeners.add(subscriber);
  if (!socket && !reconnectTimer) connect();
  else if (ready) queueMicrotask(() => { if (listeners.has(subscriber)) onReady?.(); });
  return () => {
    listeners.delete(subscriber);
    if (!listeners.size) {
      closeConnection();
      reconnectTimer = undefined;
      account = null;
      stopped = false;
    }
  };
}
