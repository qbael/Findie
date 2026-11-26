import assert from "node:assert/strict";
import test from "node:test";
import { catchupMessages, mergeMessages } from "./messages.ts";
import type { Message } from "../../shared/lib/api.ts";
const message = (id: string, sequence: number) => ({ id, sequence } as Message);

test("HTTP catchup follows every page despite global sequence gaps", async () => {
  const cursors: number[] = [];
  const received: Message[] = [];
  const after = await catchupMessages(async (cursor) => {
    cursors.push(cursor);
    return cursor === 0
      ? { items: [message("first", 4)], nextAfter: 4, hasMore: true }
      : { items: [message("last", 301)], nextAfter: 301, hasMore: false };
  }, 0, (page) => received.push(...page.items));
  assert.deepEqual(cursors, [0, 4]);
  assert.equal(after, 301);
  assert.deepEqual(received.map((row) => row.id), ["first", "last"]);
});

test("HTTP, POST and WebSocket duplicates merge once in sequence order", () => {
  assert.deepEqual(mergeMessages([message("new", 31)], [message("old", 7), message("new", 31)]).map((row) => row.id), ["old", "new"]);
});

test("invalid advancing cursors fail instead of looping forever", async () => {
  await assert.rejects(catchupMessages(async () => ({ items: [], nextAfter: 3, hasMore: true }), 3, () => {}));
});
