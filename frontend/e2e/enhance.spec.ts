import os from "node:os";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { newProjectWithClips } from "./helpers";

test("enhance: aspect, noise reduction, music, title cards, subtitles, accurate render", async ({ page }) => {
  test.setTimeout(120_000);
  await newProjectWithClips(page, "Enhance test");
  await page.getByTestId("add-all-media").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips · 0:06.0");

  await page.getByTestId("tab-enhance").click();
  await expect(page.getByTestId("enhance-panel")).toBeVisible();

  // Aspect ratio: vertical with blurred background
  await page.getByTestId("enh-frame").click();
  await page.getByTestId("aspect-9:16").click();
  await page.getByTestId("fit-fit_blur").click();
  await expect(page.getByTestId("fit-fit_blur")).toBeChecked();

  // Sound: noise reduction Medium, normalise loudness
  await page.getByTestId("enh-sound").click();
  await page.getByTestId("denoise-medium").click();
  await expect(page.getByTestId("denoise-medium")).toHaveClass(/text-cyan-glow/);
  await page.getByTestId("normalize").click();
  await expect(page.getByTestId("normalize")).toBeChecked();
  await page.getByTestId("detect-silence").click();
  await expect(page.getByText(/No silent sections|Shown for review only/)).toBeVisible({ timeout: 20_000 });

  // Music: import an MP3 through the file browser and add it as background music
  await page.getByTestId("enh-music").click();
  await page.getByTestId("import-audio").click();
  await page.getByRole("button", { name: "Up one folder" }).click();
  await page.getByTestId("fs-list").getByRole("button", { name: "Music" }).click();
  await page.getByRole("checkbox", { name: /theme\.mp3/ }).check();
  await page.getByTestId("import-selected").click();
  await expect(page.getByTestId("audio-list")).toContainText("theme.mp3");
  await page.getByTestId("as-music-theme.mp3").click();
  await expect(page.getByTestId("audio-item-music")).toBeVisible();

  // Text: opening title card, a subtitle, and SRT import
  await page.getByTestId("enh-text").click();
  await page.getByTestId("add-opening").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("4 clips · 0:09.0");
  await expect(page.getByTestId("clip-0")).toContainText("Title card");
  await page.getByTestId("srt-file").setInputFiles(path.join(os.tmpdir(), "clipship-e2e", "subs.srt"));
  await expect(page.getByTestId("subtitle-list").locator("li")).toHaveCount(2);
  await expect(page.getByLabel("Subtitle text").first()).toHaveValue("Hello there");

  // Instant preview shows the title card first
  await page.getByTestId("view-project").click();
  await expect(page.getByTestId("card-overlay")).toContainText("Enhance test");

  // Accurate render: 9:16 output that includes everything
  await page.getByTestId("render-preview").click();
  await expect(page.getByText("Rendered preview")).toBeVisible({ timeout: 90_000 });
  const video = page.getByTestId("preview-video");
  await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.videoWidth / Math.max(1, v.videoHeight)), { timeout: 10_000 }).toBeLessThan(0.6);
  await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.duration)).toBeGreaterThan(8.5);
  await page.screenshot({ path: "test-results/enhance.png" });
});
