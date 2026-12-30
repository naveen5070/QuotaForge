import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve("..", "docs", "screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

test("Full QuotaForge E2E verification, navigation, screenshots, and key lifecycle", async ({
  page,
  request,
}) => {
  const consoleErrors = [];
  const serverErrors = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    consoleErrors.push(err.message);
  });
  page.on("response", (resp) => {
    if (resp.status() >= 500) {
      serverErrors.push(`${resp.status()} ${resp.url()}`);
    }
  });

  // 1. Landing Page
  await page.goto("/");
  await expect(
    page.getByText("Give every participant AI access. Keep every request accountable.")
  ).toBeVisible();
  await page.screenshot({ path: path.join(SCREENSHOT_DIR, "landing.png"), fullPage: true });

  // 2. Enter Participant Demo
  await page.getByRole("button", { name: "Explore Participant Demo" }).click();
  await page.waitForURL("**/participant");
  await expect(page.getByText("Remaining Credits")).toBeVisible();
  await page.waitForTimeout(500);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "participant-dashboard.png"),
    fullPage: true,
  });

  // 3. Participant API Keys -> Generate Key
  await page.getByRole("link", { name: "API Keys" }).click();
  await page.waitForURL("**/participant/api-keys");
  await page.getByRole("button", { name: "Generate API Key" }).click();
  await page.getByRole("button", { name: "Generate Key" }).click();
  const keyTextEl = page.locator("span.break-all");
  await expect(keyTextEl).toBeVisible();
  const generatedKey = (await keyTextEl.textContent()).trim();
  expect(generatedKey).toMatch(/^qf_demo_/);
  await page.getByRole("button", { name: "Done" }).click();

  // 4. Participant Playground -> Execute Request (QF-P2-14: key is not stored in sessionStorage)
  await page.getByRole("link", { name: "Playground" }).click();
  await page.waitForURL("**/participant/playground");
  await page
    .getByPlaceholder("Paste your qf_demo_... or qf_live_... key (generate one in API Keys tab)")
    .fill(generatedKey);
  await page.getByRole("button", { name: "Execute Request" }).click();
  await expect(page.getByText("[SIMULATED DEMO RESPONSE]").first()).toBeVisible({ timeout: 15000 });
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "api-playground.png"),
    fullPage: true,
  });

  // 5. Participant Usage & Docs
  await page.getByRole("link", { name: "Usage" }).click();
  await page.waitForURL("**/participant/usage");
  await expect(page.getByText("My Request History")).toBeVisible();

  await page.getByRole("link", { name: "Documentation" }).click();
  await page.waitForURL("**/participant/docs");
  await expect(page.getByText("API Integration Guide")).toBeVisible();

  // 6. Independent Gateway HTTP call with the newly generated key
  const gwResp = await request.post("http://127.0.0.1:8000/v1/chat/completions", {
    headers: { Authorization: `Bearer ${generatedKey}` },
    data: {
      model: "demo-chat",
      messages: [{ role: "user", content: "Explain quota enforcement." }],
      max_tokens: 100,
    },
  });
  expect(gwResp.status()).toBe(200);
  const gwJson = await gwResp.json();
  const independentReqId = gwJson.quotaforge.request_id;
  const independentCost = gwJson.quotaforge.estimated_cost_usd;

  // 7. Switch to Admin Demo
  await page.getByRole("button", { name: "Switch to Admin Demo" }).click();
  await page.waitForURL("**/admin");
  await expect(page.getByText("Organization Overview")).toBeVisible();
  await page.waitForTimeout(700);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "admin-dashboard.png"),
    fullPage: true,
  });

  // 8. Admin Programs
  await page.getByRole("link", { name: "Programs" }).click();
  await page.waitForURL("**/admin/programs");
  await expect(page.getByText("AI Developer Talent Hunt")).toBeVisible();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "program-management.png"),
    fullPage: true,
  });

  // 9. Admin Participants (test search filter for Maya Patel)
  await page.getByRole("link", { name: "Participants" }).click();
  await page.waitForURL("**/admin/participants");
  await page.getByPlaceholder("Search by name or email...").fill("Maya");
  await expect(page.getByText("Maya Patel")).toBeVisible();

  // 10. Admin API Keys
  await page.getByRole("link", { name: "API Keys" }).click();
  await page.waitForURL("**/admin/api-keys");
  await expect(page.getByText("My Hackathon Key").first()).toBeVisible();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "api-key-management.png"),
    fullPage: true,
  });

  // 11. Admin Usage
  await page.getByRole("link", { name: "Usage" }).click();
  await page.waitForURL("**/admin/usage");
  await expect(page.getByText("Organization Overview")).toBeVisible();

  // 12. Admin Request Logs -> verify independentReqId and matching cost
  await page.getByRole("link", { name: "Request Logs" }).click();
  await page.waitForURL("**/admin/requests");
  await expect(page.getByText(independentReqId).first()).toBeVisible();
  await page.getByText(independentReqId).first().click();
  await expect(page.getByText(`$${independentCost}`).first()).toBeVisible();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "request-logs.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Close modal" }).click();

  // 13. Admin Budget Simulator
  await page.getByRole("link", { name: "Budget Simulator" }).click();
  await page.waitForURL("**/admin/simulator");
  await page.getByRole("button", { name: "Run Simulation" }).click();
  await expect(page.getByText("Suggested Equal Allocation")).toBeVisible();
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "budget-simulator.png"),
    fullPage: true,
  });

  // 14. Admin Models, Audit Logs, Settings
  await page.getByRole("link", { name: "Models and Pricing" }).click();
  await page.waitForURL("**/admin/models");
  await expect(page.getByText("demo-chat")).toBeVisible();

  await page.getByRole("link", { name: "Audit Logs" }).click();
  await page.waitForURL("**/admin/audit");
  await expect(page.getByText("Administrative Audit Logs")).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await page.waitForURL("**/admin/settings");
  await expect(page.getByText("Organization & Gateway Settings")).toBeVisible();

  // 15. Mobile viewport check & screenshot
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/admin");
  await expect(page.getByText("Organization Overview")).toBeVisible();
  const hasHorizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 2
  );
  expect(hasHorizontalOverflow).toBe(false);
  await page.screenshot({
    path: path.join(SCREENSHOT_DIR, "mobile-interface.png"),
    fullPage: false,
  });

  // 16. Revoke key (with confirmation dialog) and confirm rejection
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/admin/api-keys");
  const targetRow = page.locator("tr", { hasText: "My Hackathon Key" }).first();
  await targetRow.getByRole("button", { name: "Revoke" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Revoke Key" }).click();
  await page.waitForTimeout(400);

  const rejectedResp = await request.post("http://127.0.0.1:8000/v1/chat/completions", {
    headers: { Authorization: `Bearer ${generatedKey}` },
    data: {
      model: "demo-chat",
      messages: [{ role: "user", content: "Should be rejected" }],
      max_tokens: 32,
    },
  });
  expect(rejectedResp.status()).toBe(401);

  expect(consoleErrors).toEqual([]);
  expect(serverErrors).toEqual([]);
});
