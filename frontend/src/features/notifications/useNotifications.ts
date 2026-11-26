import { useCallback, useEffect, useRef, useState } from "react";
import { api, writeHeaders, type NotificationSummary } from "../../shared/lib/api";
import { subscribeRealtime } from "../recovery/realtime";
import type { UserProfile } from "../account/auth";

const readKey = (userId: string, conversationId: string) => `findie_read_seq_${userId}_${conversationId}`;
function readAfter(userId: string): Record<string, number> {
  const result: Record<string, number> = {};
  try {
    const prefix = `findie_read_seq_${userId}_`;
    for (let index = 0; index < localStorage.length; index++) {
      const key = localStorage.key(index);
      if (!key?.startsWith(prefix)) continue;
      const sequence = Number(localStorage.getItem(key));
      if (Number.isSafeInteger(sequence) && sequence >= 0) result[key.slice(prefix.length)] = sequence;
    }
  } catch { /* Browser storage may be disabled. */ }
  return result;
}

export function useNotifications(user: UserProfile | null, activeConversationId?: string | null) {
  const [unreadByConversation, setUnreadByConversation] = useState<Record<string, number>>({});
  const [pendingRequestsCount, setPendingRequestsCount] = useState(0);
  const [decidedRequestsCount, setDecidedRequestsCount] = useState(0);
  const requestVersion = useRef(0);
  const readsVersion = useRef(0);
  const activeRef = useRef(activeConversationId);
  activeRef.current = activeConversationId;
  const refreshRef = useRef<() => Promise<void>>(async () => {});
  const markConversationRead = useCallback((conversationId: string, sequence?: number) => {
    if (!user) return;
    readsVersion.current++;
    setUnreadByConversation((previous) => {
      const next = { ...previous };
      delete next[conversationId];
      return next;
    });
    if (sequence !== undefined && Number.isSafeInteger(sequence) && sequence >= 0) {
      try {
        const key = readKey(user.id, conversationId);
        const previous = Number(localStorage.getItem(key)) || 0;
        localStorage.setItem(key, String(Math.max(previous, sequence)));
      } catch { /* Keep in-memory state if storage is disabled. */ }
    }
  }, [user?.id]);
  const markRequestsSeen = useCallback(() => {
    setPendingRequestsCount(0);
    if (user) {
      try { localStorage.setItem(`findie_last_requests_seen_${user.id}`, new Date().toISOString()); }
      catch { /* Browser storage may be disabled. */ }
    }
  }, [user?.id]);
  const refreshSummary = useCallback(async () => {
    if (!user) return;
    const request = ++requestVersion.current;
    const readVersion = readsVersion.current;
    try {
      const summary = await api<NotificationSummary>("/api/notifications/summary", {
        method: "POST",
        headers: { ...(await writeHeaders()), "Content-Type": "application/json" },
        body: JSON.stringify({ readAfter: readAfter(user.id) }),
      });
      if (request !== requestVersion.current) return;
      if (readVersion !== readsVersion.current) { void refreshRef.current(); return; }
      setPendingRequestsCount(summary.pendingRequestsCount);
      setDecidedRequestsCount(summary.decidedRequestsCount);
      const unread: Record<string, number> = {};
      for (const conversation of summary.conversations) {
        if (conversation.id !== activeRef.current && conversation.unreadCount > 0) unread[conversation.id] = conversation.unreadCount;
      }
      setUnreadByConversation(unread);
    } catch { /* Reconnect/foreground refresh retries without a background polling loop. */ }
  }, [user?.id]);
  refreshRef.current = refreshSummary;

  useEffect(() => {
    if (!user) {
      requestVersion.current++;
      setUnreadByConversation({});
      setPendingRequestsCount(0);
      setDecidedRequestsCount(0);
      return;
    }
    const refresh = () => { if (document.visibilityState === "visible") void refreshRef.current(); };
    const unsubscribe = subscribeRealtime(user.id, refresh, refresh);
    const storage = (event: StorageEvent) => { if (event.key?.startsWith(`findie_read_seq_${user.id}_`)) refresh(); };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("storage", storage);
    refresh();
    return () => {
      requestVersion.current++;
      unsubscribe();
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("storage", storage);
    };
  }, [user?.id]);

  return {
    unreadMessagesCount: Object.values(unreadByConversation).reduce((sum, count) => sum + count, 0),
    unreadByConversation, pendingRequestsCount, decidedRequestsCount,
    markConversationRead, markRequestsSeen, refreshSummary,
  };
}
