import { expect, test } from "@playwright/test";

test("create a project, import clips in place, preview, rename, duplicate and delete", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your projects" })).toBeVisible();

  // Create
  await page.getByTestId("new-project").click();
  await page.getByTestId("prompt-input").fill("Dino Short");
  await page.getByTestId("prompt-submit").click();
  await expect(page.getByTestId("project-name")).toHaveText("Dino Short");

  // Import through the built-in browser (files referenced in place)
  await page.getByTestId("import-button").click();
  await page.getByRole("button", { name: "Gemini clips" }).click();
  await expect(page.getByTestId("fs-path")).toContainText("Gemini clips");
  await page.getByTestId("import-folder").click();

  // The corrupt file is reported with a meaningful message
  await expect(page.getByTestId("import-errors")).toContainText("broken.mp4 could not be read");
  await page.getByRole("button", { name: "OK" }).click();

  const grid = page.getByTestId("media-grid");
  await expect(page.getByTestId("media-Scene_1.mp4")).toBeVisible();
  await expect(grid.locator("li")).toHaveCount(3);
  await expect(page.getByTestId("media-Scene_1.mp4")).toContainText("360p · 24 fps");

  // Preview plays (MKV goes through a preview copy)
  await page.getByTestId("media-Scene_3.mkv").click();
  const video = page.getByTestId("preview-video");
  await expect(video).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("play-toggle").click();
  await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 10_000 }).toBeGreaterThan(0.2);
  await expect(page.getByTestId("timecode")).toContainText("/ 0:02.0");

  // Deselect: click the selected file again, or press Esc
  const card = page.getByTestId("media-Scene_3.mkv");
  await expect(card).toHaveClass(/border-cyan-glow/);
  await card.click();
  await expect(card).not.toHaveClass(/border-cyan-glow/);
  await card.click();
  await expect(card).toHaveClass(/border-cyan-glow/);
  await page.keyboard.press("Escape");
  await expect(card).not.toHaveClass(/border-cyan-glow/);

  // Rename and save
  await page.getByTestId("project-menu").click();
  await page.getByRole("button", { name: "Rename" }).click();
  await page.getByTestId("project-name-input").fill("Dino Short v2");
  await page.getByTestId("project-name-input").press("Enter");
  await expect(page.getByTestId("project-name")).toHaveText("Dino Short v2");

  await page.screenshot({ path: "test-results/workspace.png" });

  // Back to projects: duplicate then delete with confirmation
  await page.getByTestId("home-button").click();
  await expect(page.getByTestId("open-Dino Short v2")).toBeVisible();
  await page.getByTestId("duplicate-Dino Short v2").click();
  await expect(page.getByTestId("open-Dino Short v2 (copy)")).toBeVisible();
  await page.screenshot({ path: "test-results/projects.png" });
  await page.getByTestId("delete-Dino Short v2 (copy)").click();
  await expect(page.getByRole("dialog")).toContainText("original video files stay exactly where they are");
  await page.getByTestId("confirm-button").click();
  await expect(page.getByTestId("open-Dino Short v2 (copy)")).toHaveCount(0);
});

test("system check reports FFmpeg status", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("system-check-button").click();
  await expect(page.getByTestId("system-checks")).toContainText("FFmpeg");
});

test("API rejects calls without the session token", async ({ request }) => {
  const res = await request.get("/api/projects");
  expect(res.status()).toBe(401);
});
