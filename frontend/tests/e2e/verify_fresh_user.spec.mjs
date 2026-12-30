import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve("..", "docs", "screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

test("Fresh-user multi-org onboarding, invitations, gateway accounting, password recovery, isolation, and viewports", async ({
  browser,
  request,
}) => {
  const ts = Date.now();
  const orgAEmail = `alex.fresh.${ts}@university.edu`;
  const orgAName = `University AI Lab ${ts}`;
  const partEmail = `maya.fresh.${ts}@student.edu`;
  const orgBEmail = `owner.b.${ts}@secondorg.org`;

  const errors = [];
  const attachListeners = (page) => {
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        const txt = msg.text();
        if (
          !txt.includes("status of 401 (Unauthorized)") &&
          !txt.includes("status of 400 (Bad Request)")
        ) {
          errors.push(`console: ${txt}`);
        }
      }
    });
    page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
    page.on("response", (resp) => {
      if (resp.status() >= 500) errors.push(`5xx: ${resp.status()} ${resp.url()}`);
    });
  };

  // --- JOURNEY A: NEW ORGANIZATION ---
  const ctxAdmin = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const pageAdmin = await ctxAdmin.newPage();
  attachListeners(pageAdmin);

  await pageAdmin.goto("/");
  await expect(
    pageAdmin.getByText("Give every participant AI access. Keep every request accountable.")
  ).toBeVisible();
  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "landing.png"), fullPage: true });

  await pageAdmin.getByRole("link", { name: "Get Started Free" }).first().click();
  await pageAdmin.waitForURL("**/register");
  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "register.png"), fullPage: true });

  await pageAdmin.getByPlaceholder("Alex Rivera").fill("Alex Rivera");
  await pageAdmin.getByPlaceholder("alex@ai-hackathon.org").fill(orgAEmail);
  await pageAdmin.getByPlaceholder("University AI Lab").fill(orgAName);
  await pageAdmin.getByPlaceholder("At least 10 characters").fill("StrongPass!1234");
  await pageAdmin.getByPlaceholder("Repeat your password").fill("StrongPass!1234");
  await pageAdmin.getByRole("button", { name: "Create account" }).click();

  await pageAdmin.waitForURL("**/admin/onboarding");
  await expect(pageAdmin.getByText("Organization Onboarding")).toBeVisible();

  // Verify email via local dev inbox
  await pageAdmin.goto(`/dev-inbox?email=${encodeURIComponent(orgAEmail)}`);
  await expect(pageAdmin.getByText("Verify your QuotaForge email address")).toBeVisible();
  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "dev-inbox.png"), fullPage: true });
  await pageAdmin.getByRole("link", { name: "Open action link" }).first().click();
  await pageAdmin.waitForURL("**/verify-email**");
  await expect(pageAdmin.getByText("Verified", { exact: true })).toBeVisible({ timeout: 10000 });

  // Complete Onboarding Wizard
  await pageAdmin.goto("/admin/onboarding");
  await pageAdmin.getByRole("button", { name: "Save & Continue" }).click();
  await expect(pageAdmin.getByText("Choose Operating Mode")).toBeVisible();
  await pageAdmin.getByRole("button", { name: "Confirm Mode & Continue" }).click();
  await expect(pageAdmin.getByText("Simulated mode is active")).toBeVisible();
  await pageAdmin.getByRole("button", { name: "Continue to Create Program" }).click();
  await expect(pageAdmin.getByRole("heading", { name: "Create First Program" })).toBeVisible();
  await pageAdmin.getByRole("button", { name: "Create Program & Continue" }).click();
  await expect(pageAdmin.getByRole("heading", { name: "Invite First Participant" })).toBeVisible();

  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "onboarding.png"), fullPage: true });

  await pageAdmin.getByPlaceholder("participant@university.edu").fill(partEmail);
  await pageAdmin.getByRole("button", { name: "Send Invitation" }).click();
  await expect(pageAdmin.getByText("Participant invitation created!")).toBeVisible();
  await pageAdmin.getByRole("button", { name: "Complete Onboarding" }).click();
  await expect(pageAdmin.getByText("Onboarding Completed", { exact: true })).toBeVisible();

  // Confirm invitation appears in Admin Invitations
  await pageAdmin.getByRole("link", { name: "Invitations", exact: true }).click();
  await pageAdmin.waitForURL("**/admin/invitations");
  await expect(pageAdmin.getByText(partEmail)).toBeVisible();
  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "invitations.png"), fullPage: true });

  // --- JOURNEY B: NEW PARTICIPANT ---
  const ctxPart = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const pagePart = await ctxPart.newPage();
  attachListeners(pagePart);

  await pagePart.goto(`/dev-inbox?email=${encodeURIComponent(partEmail)}`);
  await expect(pagePart.getByText(`You are invited to ${orgAName}`)).toBeVisible();
  await pagePart.getByRole("link", { name: "Open action link" }).first().click();
  await pagePart.waitForURL("**/accept-invitation**");
  await expect(pagePart.getByText(orgAName)).toBeVisible();
  await expect(pagePart.getByText("Hackathon Cohort 1")).toBeVisible();

  await pagePart.getByPlaceholder("Maya Lin").fill("Maya Lin");
  await pagePart.getByPlaceholder("At least 10 characters").fill("MayaPass!1234");
  await pagePart.getByRole("button", { name: "Accept invitation & join" }).click();
  await pagePart.waitForURL("**/participant");
  await expect(pagePart.getByText("Remaining Credits")).toBeVisible();
  await expect(pagePart.getByText("$2.5000").first()).toBeVisible();

  // Generate API key & run Playground
  await pagePart.getByRole("link", { name: "API Keys" }).click();
  await pagePart.waitForURL("**/participant/api-keys");
  await pagePart.getByRole("button", { name: "Generate API Key" }).click();
  await pagePart.getByRole("button", { name: "Generate Key" }).click();
  const keyTextEl = pagePart.locator("span.break-all");
  await expect(keyTextEl).toBeVisible();
  const rawKey = (await keyTextEl.textContent()).trim();
  expect(rawKey).toMatch(/^qf_/);
  await pagePart.getByRole("button", { name: "Done" }).click();

  await pagePart.getByRole("link", { name: "Playground" }).click();
  await pagePart.waitForURL("**/participant/playground");
  await pagePart
    .getByPlaceholder("Paste your qf_demo_... or qf_live_... key (generate one in API Keys tab)")
    .fill(rawKey);
  await pagePart.getByRole("button", { name: "Execute Request" }).click();
  await expect(pagePart.getByText("[SIMULATED DEMO RESPONSE]").first()).toBeVisible({
    timeout: 15000,
  });

  // --- JOURNEY C: INDEPENDENT GATEWAY ACCOUNTING & REVOCATION ---
  const gwResp = await request.post("http://127.0.0.1:8000/v1/chat/completions", {
    headers: { Authorization: `Bearer ${rawKey}` },
    data: {
      model: "demo-chat",
      messages: [{ role: "user", content: "Explain retrieval augmented generation in simple terms." }],
      max_tokens: 120,
    },
  });
  expect(gwResp.status()).toBe(200);
  const gwJson = await gwResp.json();
  const reqId = gwJson.quotaforge.request_id;

  await pageAdmin.getByRole("link", { name: "Request Logs" }).click();
  await pageAdmin.waitForURL("**/admin/requests");
  await expect(pageAdmin.getByText(reqId)).toBeVisible({ timeout: 10000 });

  // Revoke key from participant workspace (confirm dialog) & verify 401
  await pagePart.getByRole("link", { name: "API Keys" }).click();
  await pagePart.waitForURL("**/participant/api-keys");
  await pagePart.getByRole("button", { name: "Revoke" }).first().click();
  await pagePart.getByRole("dialog").getByRole("button", { name: "Revoke Key" }).click();
  await expect(pagePart.getByText("revoked").first()).toBeVisible();

  const revokedResp = await request.post("http://127.0.0.1:8000/v1/chat/completions", {
    headers: { Authorization: `Bearer ${rawKey}` },
    data: {
      model: "demo-chat",
      messages: [{ role: "user", content: "Should fail" }],
      max_tokens: 32,
    },
  });
  expect(revokedResp.status()).toBe(401);

  // --- JOURNEY D: PASSWORD RECOVERY ---
  await pageAdmin.getByRole("button", { name: "Sign out" }).click();
  await pageAdmin.waitForURL("**/");
  await pageAdmin.goto("/login");
  await pageAdmin.getByRole("link", { name: "Forgot password?" }).click();
  await pageAdmin.waitForURL("**/forgot-password");
  await pageAdmin.getByPlaceholder("name@organization.org").fill(orgAEmail);
  await pageAdmin.getByRole("button", { name: "Send reset link" }).click();
  await expect(pageAdmin.getByText(/If an account with that email exists/i)).toBeVisible();

  await pageAdmin.getByRole("link", { name: "Open local test inbox" }).click();
  await pageAdmin.waitForURL("**/dev-inbox**");
  await expect(pageAdmin.getByText("Reset your QuotaForge password")).toBeVisible();
  const resetHref = await pageAdmin
    .getByRole("link", { name: "Open action link" })
    .first()
    .getAttribute("href");
  await pageAdmin.getByRole("link", { name: "Open action link" }).first().click();
  await pageAdmin.waitForURL("**/reset-password**");
  await pageAdmin.getByPlaceholder("At least 10 characters").fill("UpdatedPass!5678");
  await pageAdmin.getByPlaceholder("Repeat new password").fill("UpdatedPass!5678");
  await pageAdmin.getByRole("button", { name: "Reset password" }).click();
  await expect(pageAdmin.getByText("Password updated")).toBeVisible();

  // Old password fails, new password succeeds, reset link cannot be reused
  await pageAdmin.goto("/login");
  await pageAdmin.getByPlaceholder("name@organization.org").fill(orgAEmail);
  await pageAdmin.getByPlaceholder("••••••••••••").fill("StrongPass!1234");
  await pageAdmin.getByRole("button", { name: "Sign in" }).click();
  await expect(pageAdmin.getByText(/Invalid email or password/i)).toBeVisible();

  await pageAdmin.getByPlaceholder("••••••••••••").fill("UpdatedPass!5678");
  await pageAdmin.getByRole("button", { name: "Sign in" }).click();
  await pageAdmin.waitForURL("**/admin");

  await pageAdmin.goto(resetHref);
  await pageAdmin.getByPlaceholder("At least 10 characters").fill("ReuseAttempt!9999");
  await pageAdmin.getByPlaceholder("Repeat new password").fill("ReuseAttempt!9999");
  await pageAdmin.getByRole("button", { name: "Reset password" }).click();
  await expect(pageAdmin.getByText(/invalid, expired, or already used/i)).toBeVisible();

  // --- JOURNEY E: SECOND ORGANIZATION ISOLATION ---
  const ctxOrgB = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const pageOrgB = await ctxOrgB.newPage();
  attachListeners(pageOrgB);
  await pageOrgB.goto("/register");
  await pageOrgB.getByPlaceholder("Alex Rivera").fill("Beta Owner");
  await pageOrgB.getByPlaceholder("alex@ai-hackathon.org").fill(orgBEmail);
  await pageOrgB.getByPlaceholder("University AI Lab").fill(`Second Org ${ts}`);
  await pageOrgB.getByPlaceholder("At least 10 characters").fill("BetaPass!1234");
  await pageOrgB.getByPlaceholder("Repeat your password").fill("BetaPass!1234");
  await pageOrgB.getByRole("button", { name: "Create account" }).click();
  await pageOrgB.waitForURL("**/admin/onboarding");
  await pageOrgB.getByRole("link", { name: "Programs" }).click();
  await pageOrgB.waitForURL("**/admin/programs");
  await expect(pageOrgB.getByText("Hackathon Cohort 1")).toHaveCount(0);
  await pageOrgB.getByRole("link", { name: "Request Logs" }).click();
  await pageOrgB.waitForURL("**/admin/requests");
  await expect(pageOrgB.getByText(reqId)).toHaveCount(0);

  // --- RESPONSIVE OVERFLOW CHECK (Tablet & Mobile) ---
  for (const vp of [
    { width: 768, height: 1024 },
    { width: 390, height: 844 },
  ]) {
    await pageAdmin.setViewportSize(vp);
    await pageAdmin.goto("/");
    const overflowLanding = await pageAdmin.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(overflowLanding).toBe(false);

    await pageAdmin.goto("/admin");
    const overflowAdmin = await pageAdmin.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(overflowAdmin).toBe(false);
  }

  await pageAdmin.setViewportSize({ width: 390, height: 844 });
  await pageAdmin.goto("/admin");
  await pageAdmin.screenshot({ path: path.join(SCREENSHOT_DIR, "mobile-admin.png"), fullPage: true });

  expect(errors).toEqual([]);

  await ctxAdmin.close();
  await ctxPart.close();
  await ctxOrgB.close();
});
