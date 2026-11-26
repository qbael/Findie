import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

test("two browsers exchange a message through Vite, FastAPI and PostgreSQL", async ({ browser, baseURL }) => {
  test.skip(process.env.FINDIE_INTEGRATION !== "1", "requires a disposable PostgreSQL pair");
  const root = fileURLToPath(new URL("../../../", import.meta.url));
  const fixture = JSON.parse(execFileSync("uv", [
    "run", "--project", "backend", "--frozen", "python", "-m", "backend.tests.fixtures.seed_browser",
  ], { cwd: root, encoding: "utf8" })) as { conversationId: string; finder: string; seeker: string };
  const finder = await browser.newContext();
  const seeker = await browser.newContext();
  try {
    await finder.addCookies([{ name: "Findie.Session", value: fixture.finder, url: baseURL!, httpOnly: true }]);
    await seeker.addCookies([{ name: "Findie.Session", value: fixture.seeker, url: baseURL!, httpOnly: true }]);
    const sender = await finder.newPage();
    const recipient = await seeker.newPage();
    const ready = new Promise<void>((resolve) => recipient.on("websocket", (socket) => {
      if (socket.url().endsWith("/api/ws")) {
        socket.on("framereceived", ({ payload }) => {
          if (typeof payload === "string" && JSON.parse(payload).type === "ready") resolve();
        });
      }
    }));
    const path = `/messages?conversation=${fixture.conversationId}`;
    await Promise.all([sender.goto(baseURL + path), recipient.goto(baseURL + path), ready]);
    await expect(recipient.getByLabel("Nội dung hội thoại")).toHaveAttribute("aria-busy", "false");
    await sender.getByRole("textbox", { name: "Nội dung tin nhắn" }).fill("Tin nhắn qua stack thật");
    await sender.getByRole("button", { name: "Gửi", exact: false }).click();
    await expect(recipient.getByText("Tin nhắn qua stack thật", { exact: true })).toBeVisible();
    await recipient.reload();
    await expect(recipient.getByText("Tin nhắn qua stack thật", { exact: true })).toHaveCount(1);
  } finally {
    await Promise.all([finder.close(), seeker.close()]);
  }
});
