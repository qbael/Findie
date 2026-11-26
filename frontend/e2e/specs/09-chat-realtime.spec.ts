import { test, expect, type WebSocketRoute } from "@playwright/test";
import { setupDefaultApiMocks, defaultMockUser } from "../utils/mockApi";

test("native WebSocket updates chat immediately and reconnect catches up every history page", async ({ page }) => {
  await setupDefaultApiMocks(page);
  const conversationId = "00000000-0000-0000-0000-000000000123";
  const itemId = "e4b2d380-6bc7-4d98-b80c-e2f4a56c0001";
  const chat = { id: conversationId, itemId, claimantUserId: defaultMockUser.id,
    reviewerUserId: "finder", canSend: true, createdAt: "2026-11-01T00:00:00Z" };
  const rows: Array<Record<string, unknown>> = [];
  const cursors: number[] = [];
  let connectionCount = 0;
  let current: WebSocketRoute | undefined;
  await page.routeWebSocket("**/api/ws", (socket) => {
    current = socket;
    connectionCount++;
    socket.send(JSON.stringify({ type: "ready" }));
    socket.onMessage(() => socket.send(JSON.stringify({ type: "pong" })));
  });
  await page.route(/\/api\/conversations(\?.*)?$/, (route) => route.fulfill({ json: {
    items: [chat], page: 1, pageSize: 15, hasMore: false, totalPages: 1,
  } }));
  await page.route(`**/api/conversations/${conversationId}`, (route) => route.fulfill({ json: chat }));
  await page.route(`**/api/conversations/${conversationId}/messages?*`, async (route) => {
    const url = new URL(route.request().url());
    const after = Number(url.searchParams.get("after"));
    const limit = Number(url.searchParams.get("limit"));
    cursors.push(after);
    const remaining = rows.filter((row) => Number(row.sequence) > after);
    const items = remaining.slice(0, limit);
    await route.fulfill({ json: { items, nextAfter: items.at(-1)?.sequence ?? after, hasMore: remaining.length > limit } });
  });
  const message = (sequence: number, body: string) => ({ id: `message-${sequence}`, conversationId,
    senderUserId: "finder", clientMessageId: `client-${sequence}`, sequence, body, createdAt: "2026-11-01T00:00:00Z" });
  await page.goto(`/messages?conversation=${conversationId}`);
  await expect(page.getByRole("textbox", { name: "Nội dung tin nhắn" })).toBeVisible();
  await expect.poll(() => connectionCount).toBe(1);
  await expect.poll(() => cursors.length).toBeGreaterThan(0);
  await expect(page.getByLabel("Nội dung hội thoại")).toHaveAttribute("aria-busy", "false");
  const live = message(7, "Tin đến trực tiếp qua WebSocket");
  rows.push(live);
  const requestsBeforeEvent = cursors.length;
  current!.send(JSON.stringify({ type: "message", conversationId, itemId, senderUserId: "finder", message: live }));
  current!.send(JSON.stringify({ type: "message", conversationId, itemId, senderUserId: "finder", message: live }));
  await expect(page.getByText(live.body, { exact: true })).toHaveCount(1);
  expect(cursors.length).toBe(requestsBeforeEvent);

  for (let index = 1; index <= 120; index++) rows.push(message(7 + index * 3, `Tin tải bù ${index}`));
  await current!.close({ code: 1012, reason: "restart" });
  await expect.poll(() => connectionCount).toBe(2);
  await expect(page.getByText("Tin tải bù 120", { exact: true })).toBeVisible();
  await expect(page.locator(".message-history article.message")).toHaveCount(121);
  await expect(page.getByText(live.body, { exact: true })).toHaveCount(1);
  expect(cursors.some((cursor) => cursor > 7)).toBe(true);
});
