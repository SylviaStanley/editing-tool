import { expect, test } from "@playwright/test";
import { newProjectWithClips } from "./helpers";

test("export the whole video as MP4 with progress and a completion screen", async ({ page }) => {
  test.setTimeout(120_000);
  await newProjectWithClips(page, "Export test");
  await expect(page.getByTestId("export-button")).toBeDisabled();
  await page.getByTestId("add-all-media").click();
  await page.getByTestId("transition-0").click();
  await page.getByTestId("tt-crossfade").click();
  await page.getByTestId("apply-transition").click();

  await page.getByTestId("export-button").click();
  await expect(page.getByTestId("quality-high")).toBeChecked();
  await expect(page.getByTestId("export-name")).toHaveValue("Export test");
  await expect(page.getByTestId("export-estimate")).toContainText("640×360");
  await expect(page.getByTestId("export-estimate")).toContainText("No watermark");
  await expect(page.getByTestId("export-capped")).toContainText("Your clips are 360p, so this exports at 640×360 instead of 1080p");
  await page.getByTestId("quality-medium").click();
  await page.getByTestId("export-name").fill("My final cut");
  await page.getByTestId("start-export").click();

  await expect(page.getByTestId("export-done")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("export-file")).toHaveText("My final cut.mp4");
  const video = page.getByTestId("export-video");
  await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.duration), { timeout: 10_000 }).toBeGreaterThan(5);
  await page.screenshot({ path: "test-results/export.png" });

  // Exporting again with the same name never overwrites
  await page.getByRole("button", { name: "Export again" }).click();
  await page.getByTestId("export-name").fill("My final cut");
  await page.getByTestId("quality-low").click();
  await page.getByTestId("start-export").click();
  await expect(page.getByTestId("export-file")).toHaveText("My final cut (2).mp4", { timeout: 90_000 });
});
