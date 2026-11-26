import type { Message, MessagePage } from "../../shared/lib/api.ts";

export function mergeMessages(previous: Message[], incoming: Message[]): Message[] {
  return [...new Map([...previous, ...incoming].map((message) => [message.id, message])).values()]
    .sort((a, b) => a.sequence - b.sequence);
}

export async function catchupMessages(
  fetchPage: (after: number) => Promise<MessagePage>,
  after: number,
  receive: (page: MessagePage) => void,
): Promise<number> {
  let cursor = after;
  for (;;) {
    const page = await fetchPage(cursor);
    if (!Number.isSafeInteger(page.nextAfter) || page.nextAfter < cursor || (page.hasMore && page.nextAfter === cursor)) {
      throw new Error("Cursor lịch sử hội thoại không hợp lệ.");
    }
    receive(page);
    cursor = page.nextAfter;
    if (!page.hasMore) return cursor;
  }
}
