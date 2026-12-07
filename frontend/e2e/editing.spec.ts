import { expect, test } from "@playwright/test";
import { newProjectWithClips } from "./helpers";

test("build a sequence, add a transition, split, undo and render a preview", async ({ page }) => {
  await newProjectWithClips(page, "Edit test");

  await page.getByTestId("add-all-media").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips · 0:06.0");

  // Transition between clip 1 and 2
  await page.getByTestId("transition-0").click();
  await page.getByTestId("tt-fade_black").click();
  await page.getByTestId("apply-transition").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips · 0:05.2");

  // Apply crossfade to all
  await page.getByTestId("transition-1").click();
  await page.getByTestId("tt-crossfade").click();
  await page.getByTestId("apply-all-transitions").click();

  // Select clip 2, change speed, then undo it
  await page.getByTestId("clip-1").click();
  await expect(page.getByTestId("arrange-panel")).toBeVisible();
  const before = await page.getByTestId("timeline-summary").textContent();
  await page.getByTestId("speed-2").click();
  await expect(page.getByTestId("timeline-summary")).not.toHaveText(before!);
  await page.getByTestId("undo").click();
  await expect(page.getByTestId("timeline-summary")).toHaveText(before!);

  // Split at the playhead: seek inside the clip first
  const seek = page.getByLabel("Seek");
  await seek.fill("1");
  await page.getByTestId("split").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("4 clips");

  // Fix: rotate
  await page.getByTestId("tab-fix").click();
  await page.getByTestId("rotate-right").click();
  await expect(page.getByTestId("fix-panel")).toContainText("Rotated 90°");

  // Timeline view toggle
  await page.getByTestId("view-timeline").click();
  await expect(page.getByTestId("timeline-view")).toBeVisible();

  // Rendered preview
  await page.getByTestId("render-preview").click();
  const video = page.getByTestId("preview-video");
  await expect(page.getByText("Rendered preview")).toBeVisible({ timeout: 60_000 });
  await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.duration), { timeout: 10_000 }).toBeGreaterThan(3);
  await page.screenshot({ path: "test-results/editing.png" });
});
