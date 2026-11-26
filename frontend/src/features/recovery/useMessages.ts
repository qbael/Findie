import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Message, type MessagePage } from "../../shared/lib/api";
import { catchupMessages, mergeMessages } from "./messages";
import { subscribeRealtime } from "./realtime";

export function useMessages(conversationId: string, itemId: string, userId: string,
  onRead?: (id: string, sequence?: number) => void, onChange?: () => void) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const readRef = useRef(onRead);
  const changeRef = useRef(onChange);
  readRef.current = onRead;
  changeRef.current = onChange;
  const loadRef = useRef<() => void>(() => {});
  const reload = useCallback(() => loadRef.current(), []);
  const addMessage = useCallback((message: Message) => setMessages((previous) => mergeMessages(previous, [message])), []);

  useEffect(() => {
    let active = true;
    let loadingHistory = false;
    let reloadRequested = false;
    let cursor = 0;
    let historyComplete = false;
    let buffered: Message[] = [];
    const abort = new AbortController();
    setMessages([]);
    const append = (incoming: Message[], markRead = historyComplete && !loadingHistory) => {
      if (!active || !incoming.length) return;
      setMessages((previous) => mergeMessages(previous, incoming));
      if (markRead && document.visibilityState === "visible") {
        readRef.current?.(conversationId, Math.max(...incoming.map((message) => message.sequence)));
      }
    };
    const load = async () => {
      if (loadingHistory) { reloadRequested = true; return; }
      loadingHistory = true;
      setLoading(true);
      setError(null);
      try {
        do {
          reloadRequested = false;
          // Only fully fetched HTTP pages advance this cursor; WebSocket sequence gaps are normal.
          cursor = await catchupMessages((after) => api<MessagePage>(
            `/api/conversations/${conversationId}/messages?after=${after}&limit=100`,
            { signal: abort.signal },
          ), cursor, (page) => append(page.items));
        } while (active && reloadRequested);
        historyComplete = true;
        if (active && document.visibilityState === "visible") readRef.current?.(conversationId, cursor);
      } catch (cause) {
        historyComplete = false;
        if (active) setError(cause instanceof Error ? cause : new Error("Chưa tải được hội thoại."));
      } finally {
        loadingHistory = false;
        if (active) {
          append(buffered);
          buffered = [];
          setLoading(false);
        }
      }
    };
    loadRef.current = () => { void load(); };
    const unsubscribe = subscribeRealtime(userId, (event) => {
      if (event.type === "message" && event.conversationId === conversationId) {
        if (loadingHistory) buffered.push(event.message);
        else append([event.message]);
      } else if (event.type !== "message" && event.itemId === itemId) {
        changeRef.current?.();
      }
    }, () => { void load(); changeRef.current?.(); });
    const foreground = () => {
      if (document.visibilityState === "visible") { void load(); changeRef.current?.(); }
    };
    document.addEventListener("visibilitychange", foreground);
    window.addEventListener("online", foreground);
    void load();
    return () => {
      active = false;
      abort.abort();
      unsubscribe();
      document.removeEventListener("visibilitychange", foreground);
      window.removeEventListener("online", foreground);
      loadRef.current = () => {};
    };
  }, [conversationId, itemId, userId]);
  return { messages, loading, error, reload, addMessage };
}
