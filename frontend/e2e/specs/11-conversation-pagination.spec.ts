import { expect, test } from "@playwright/test";
import { defaultMockUser, setupDefaultApiMocks } from "../utils/mockApi";

test("conversation pagination hides one page and fits on one row when needed", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await setupDefaultApiMocks(page);
  const chat = {
    id: "00000000-0000-0000-0000-000000000123",
    itemId: "e4b2d380-6bc7-4d98-b80c-e2f4a56c0001",
    claimantUserId: defaultMockUser.id,
    reviewerUserId: "finder",
    canSend: true,
    createdAt: "2026-11-01T00:00:00Z",
  };
  let totalPages = 1;
  await page.route(/\/api\/conversations\?/, (route) => {
    const currentPage = Number(new URL(route.request().url()).searchParams.get("page"));
    return route.fulfill({ json: {
      items: currentPage <= totalPages ? [chat] : [],
      page: currentPage,
      pageSize: 15,
      hasMore: currentPage < totalPages,
      totalPages,
    } });
  });
  await page.route(`**/api/conversations/${chat.id}`, (route) => route.fulfill({ json: chat }));
  await page.route(`**/api/conversations/${chat.id}/messages?*`, (route) =>
    route.fulfill({ json: { items: [], nextAfter: 0, hasMore: false } }),
  );

  const pagination = page.getByRole("navigation", { name: "Phân trang" });
  const previous = pagination.getByRole("link", { name: "Trang trước" });
  const next = pagination.getByRole("link", { name: "Trang tiếp" });
  await page.goto("/messages");
  await expect(page.getByRole("link", { name: /Món đồ #e4b2d380/ })).toBeVisible();
  await expect(pagination).toHaveCount(0);

  totalPages = 2;
  await page.reload();
  await expect(pagination.getByText("Trang 1 / 2")).toBeVisible();
  await expect(previous).toBeDisabled();
  for (const width of [320, 1024]) {
    await page.setViewportSize({ width, height: 800 });
    const centers = await pagination.locator(":scope > *").evaluateAll((children) =>
      children.map((child) => {
        const bounds = child.getBoundingClientRect();
        return bounds.top + bounds.height / 2;
      }),
    );
    expect(Math.max(...centers) - Math.min(...centers)).toBeLessThan(1);
  }
  await next.click();
  await expect(pagination.getByText("Trang 2 / 2")).toBeVisible();
  await expect(next).toBeDisabled();
  await previous.click();
  await expect(pagination.getByText("Trang 1 / 2")).toBeVisible();

  totalPages = 1;
  await page.goto("/messages?page=2");
  await previous.click();
  await expect(page).toHaveURL(/\/messages\?page=1$/);
  await expect(pagination).toHaveCount(0);
});
