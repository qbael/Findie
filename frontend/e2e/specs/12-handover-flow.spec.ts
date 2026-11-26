import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import type { Claim, Item } from "../../src/shared/lib/api";
import { defaultMockStaffUser, defaultMockUser, setupDefaultApiMocks } from "../utils/mockApi";

const [sampleItem]: Item[] = JSON.parse(readFileSync(new URL("../fixtures/mock-items.json", import.meta.url), "utf8"));

test("người giữ duyệt yêu cầu rồi ghi nhận bàn giao trong hội thoại", async ({ page }) => {
  const item = { ...sampleItem, canClaim: false };
  const claim: Claim = {
    id: "c1a2b3c4-d5e6-4a7b-8c9d-0e1f2a3b4c5d",
    itemId: item.id,
    reviewerUserId: defaultMockUser.id,
    claimantUserId: "u-owner-test",
    status: "pending",
    stale: false,
    createdAt: item.createdAt,
    decidedAt: null,
    decisionNote: null,
    conversationId: null,
    answers: [{ slot: 1, questionText: "Móc khóa có hình gì?", answerText: "Hình Doraemon" }],
  };
  await page.setViewportSize({ width: 320, height: 800 });
  await setupDefaultApiMocks(page, { items: [item] });
  await page.route("**/api/claims?*", (route) => route.fulfill({ json: { items: [claim], page: 1, pageSize: 10, totalPages: 1 } }));
  await page.route(`**/api/claims/${claim.id}`, (route) => route.fulfill({ json: claim }));
  const decisions: string[] = [];
  await page.route(`**/api/claims/${claim.id}/decision`, (route) => {
    const { decision } = route.request().postDataJSON();
    decisions.push(decision);
    claim.status = decision;
    claim.conversationId = decision === "approved" ? claim.id : null;
    return route.fulfill({ json: claim });
  });
  const conversation = () => ({
    id: claim.id, itemId: item.id, reviewerUserId: claim.reviewerUserId,
    claimantUserId: claim.claimantUserId, createdAt: claim.createdAt,
    itemTitle: item.lifecycle === "active" ? item.title : null,
    canSend: item.lifecycle === "active",
  });
  await page.route("**/api/conversations?*", (route) => route.fulfill({ json: { items: [conversation()], page: 1, totalPages: 1 } }));
  await page.route(`**/api/conversations/${claim.id}`, (route) => route.fulfill({ json: conversation() }));
  await page.route(`**/api/conversations/${claim.id}/messages?*`, (route) => route.fulfill({ json: {
    items: [{ id: "test-message", senderUserId: claim.claimantUserId, body: "Mình hẹn ở sảnh A nhé.", sequence: 1, createdAt: claim.createdAt }],
    nextAfter: 1,
    hasMore: false,
  } }));
  await page.route(`**/api/items/${item.id}/return`, (route) => {
    expect(route.request().postDataJSON()).toEqual({ rowVersion: item.rowVersion, confirmedPhysicalHandover: true, claimId: claim.id });
    item.lifecycle = "returned";
    return route.fulfill({ status: 201, json: { id: "test-handover" } });
  });

  await page.goto("/requests");
  await expect(page.getByText("Cần bạn xét duyệt")).toBeVisible();
  await page.getByRole("link", { name: "Xét duyệt yêu cầu" }).click();
  await page.getByRole("button", { name: "Từ chối yêu cầu", exact: true }).click();
  const rejection = page.getByRole("dialog", { name: "Từ chối yêu cầu nhận đồ?" });
  await expect(rejection).toBeVisible();
  await rejection.getByRole("button", { name: "Quay lại" }).click();
  expect(decisions).toEqual([]);

  const approve = page.getByRole("button", { name: "Chấp thuận yêu cầu" });
  await expect(approve).toBeDisabled();
  await page.getByRole("checkbox", { name: /đã kiểm tra thông tin xác minh/i }).check();
  await approve.click();
  await page.getByRole("link", { name: "Hẹn trao trả" }).click();
  expect(decisions).toEqual(["approved"]);
  await expect(page.getByRole("link", { name: /Chìa khóa Honda/ })).toBeVisible();
  await page.getByRole("button", { name: "Xác nhận đã trao trả" }).click();
  const handover = page.getByRole("dialog", { name: "Xác nhận đã bàn giao món đồ?" });
  const confirm = handover.getByRole("button", { name: "Ghi nhận đã trao trả" });
  await expect(confirm).toBeDisabled();
  await handover.getByRole("checkbox").check();
  await confirm.click();
  await expect(page.getByText("Đã ghi nhận bàn giao. Bạn vẫn có thể đọc lại tin nhắn.")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Nội dung tin nhắn" })).toHaveCount(0);
  await expect(page.getByText("Mình hẹn ở sảnh A nhé.")).toBeVisible();
});

test("bàn giao trực tiếp hiển thị kết quả và dẫn đến lịch sử", async ({ page }) => {
  const item = { ...sampleItem, custody: { ...sampleItem.custody, kind: "external" }, canClaim: false };
  const event = { id: "external-handover", itemId: item.id, eventKind: "returned", custodyVersion: 2, occurredAt: item.createdAt };
  await setupDefaultApiMocks(page, { items: [item] });
  await page.route(`**/api/items/${item.id}/return`, (route) => {
    expect(route.request().postDataJSON()).toEqual({
      rowVersion: item.rowVersion, confirmedPhysicalHandover: true, verificationNote: null,
    });
    item.lifecycle = "returned";
    return route.fulfill({ status: 201, json: event });
  });
  await page.route(`**/api/items/${item.id}/custody-events?*`, (route) =>
    route.fulfill({ json: { items: [event], page: 1, totalPages: 1 } }),
  );

  await page.goto(`/items/${item.id}/return`);
  const confirm = page.getByRole("button", { name: "Xác nhận đã trao trả" });
  await expect(confirm).toBeDisabled();
  await page.getByRole("checkbox").check();
  await confirm.click();
  await expect(page.getByRole("heading", { name: "Đã ghi nhận trao trả" })).toBeVisible();
  await page.getByRole("link", { name: "Xem lịch sử bàn giao" }).click();
  await expect(page.getByText("Đã trao trả cho chủ sở hữu")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Phân trang" })).toHaveCount(0);
});

test("nhân viên Hub ghi chú xác minh trước khi hoàn tất trao trả", async ({ page }) => {
  const item = { ...sampleItem, custody: { ...sampleItem.custody, kind: "point" }, canClaim: false };
  await page.setViewportSize({ width: 375, height: 800 });
  await setupDefaultApiMocks(page, { user: defaultMockStaffUser, items: [item] });
  await page.route(`**/api/items/${item.id}/return`, (route) => {
    expect(route.request().postDataJSON()).toEqual({
      rowVersion: item.rowVersion, confirmedPhysicalHandover: true, verificationNote: "Đã nhận diện đúng móc khóa.",
    });
    item.lifecycle = "returned";
    return route.fulfill({ status: 201, json: { id: "hub-handover" } });
  });

  await page.goto("/hub/inventory");
  const trigger = page.getByRole("button", { name: "Trao trả", exact: true });
  const dialog = page.getByRole("dialog", { name: "Ghi nhận bàn giao tại Hub" });
  await trigger.click();
  await expect(dialog.getByText(item.title)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await trigger.click();
  const confirm = dialog.getByRole("button", { name: "Xác nhận đã trao trả" });
  await dialog.getByRole("checkbox").check();
  await expect(confirm).toBeDisabled();
  await dialog.getByRole("textbox", { name: /Ghi chú xác minh/ }).fill("Đã nhận diện đúng móc khóa.");
  await confirm.click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(`Đã ghi nhận trao trả món đồ “${item.title}”.`)).toBeVisible();
  await expect(trigger).toHaveCount(0);
});
