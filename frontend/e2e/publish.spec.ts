import { expect, test, type Page } from "@playwright/test";
import { newProjectWithClips } from "./helpers";

// Uses the fake keychain and fake platform endpoints configured in playwright.config.ts.
const H = { "x-clipship-token": "e2e-token" };

async function connect(page: Page, provider: "google" | "meta") {
  const { authUrl } = await (await page.request.post(`/api/oauth/${provider}/start`, { headers: H })).json();
  const state = new URL(authUrl).searchParams.get("state")!;
  // What the provider's redirect would do after the person signs in:
  const r = await page.request.get(`/api/oauth/${provider}/callback?code=good-code&state=${state}`);
  expect(r.status()).toBe(200);
}

test("publish to YouTube, Instagram and Facebook with review, AI question and results", async ({ page }) => {
  test.setTimeout(120_000);
  await newProjectWithClips(page, "Publish test");
  await page.getByTestId("add-all-media").click();
  await page.getByTestId("tab-enhance").click();
  await page.getByTestId("enh-frame").click();
  await page.getByTestId("aspect-9:16").click();

  // Publish without an export asks to export first
  await page.getByTestId("publish-button").click();
  await expect(page.getByTestId("publish-export-first")).toBeVisible();
  await page.getByTestId("publish-export-first").click();
  await page.getByTestId("quality-low").click();
  await page.getByTestId("start-export").click();
  await expect(page.getByTestId("export-done")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByTestId("step-video")).toContainText("Publish test.mp4");

  // Accounts: set up both developer apps (saved to the keychain), then connect
  await page.getByTestId("manage-accounts").click();
  for (const p of ["google", "meta"] as const) {
    await page.getByTestId(`setup-${p}`).click();
    await expect(page.getByTestId("redirect-uri")).toContainText(`/api/oauth/${p}/callback`);
    await page.getByTestId("client-id").fill(`${p}-client-id-1234567890`);
    await page.getByTestId("client-secret").fill("s3cret");
    await page.getByTestId("save-provider").click();
    await expect(page.getByTestId(`connect-${p}`)).toBeVisible();
    await connect(page, p);
  }
  await page.getByRole("button", { name: "Close" }).last().click();
  await page.getByTestId("manage-accounts").click();
  await expect(page.getByTestId("account-youtube")).toContainText("Adora Creates");
  await expect(page.getByTestId("account-instagram")).toContainText("@adora.ig");
  await page.getByRole("button", { name: "Close" }).last().click();

  await page.getByTestId("publish-next").click();
  for (const p of ["youtube", "instagram", "facebook"]) await page.getByTestId(`platform-${p}`).check();
  await page.getByTestId("publish-next").click();

  await page.getByTestId("pub-title").fill("Dinosaur day");
  await page.getByTestId("pub-description").fill("A short film.");
  await page.getByTestId("pub-hashtags").fill("#dino #shorts");
  await page.getByTestId("publish-next").click();

  await expect(page.getByTestId("privacy-private")).toHaveClass(/text-cyan-glow/); // Private by default
  await page.getByTestId("publish-next").click();

  // AI question: nothing preselected, can't continue until answered
  await expect(page.getByTestId("ai-yes")).not.toBeChecked();
  await expect(page.getByTestId("ai-no")).not.toBeChecked();
  await expect(page.getByTestId("publish-next")).toBeDisabled();
  await page.getByTestId("ai-yes").check();
  await page.getByTestId("publish-next").click();

  await expect(page.getByTestId("review-youtube")).toContainText("Dinosaur day");
  await expect(page.getByTestId("review-instagram")).toContainText("#dino #shorts");
  await expect(page.getByTestId("review-youtube")).toContainText("Short");
  await page.screenshot({ path: "test-results/publish-review.png" });
  await page.getByTestId("approve-publish").click();

  for (const p of ["youtube", "instagram", "facebook"]) {
    await expect(page.getByTestId(`result-${p}`).getByTestId("result-status")).toHaveText("Published", { timeout: 30_000 });
  }
  await expect(page.getByTestId("result-youtube")).toContainText("Open on YouTube");
  await page.screenshot({ path: "test-results/publish-results.png" });
});
