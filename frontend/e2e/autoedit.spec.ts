import { expect, test } from "@playwright/test";

test("Auto Edit: pick a folder, validate and fix scene numbers, build an editable project", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("new-project").click();
  await page.getByTestId("prompt-input").fill("Auto test");
  await page.getByTestId("prompt-submit").click();

  await page.getByTestId("mode-auto").click();
  await page.getByTestId("auto-choose-folder").click();
  await page.getByRole("button", { name: "Gemini clips" }).click();
  await page.getByTestId("import-folder").click();

  // Scenes detected and validated
  await expect(page.getByTestId("scan-ok")).toContainText("3 scenes found");
  await expect(page.getByTestId("scene-badge-Scene_3.mkv")).toHaveText("Scene 3");

  // Make a duplicate on purpose, then fix it (files are never renamed)
  const input = page.getByLabel("Scene number for Scene_3.mkv");
  await input.fill("2");
  await input.press("Enter");
  await expect(page.getByTestId("scan-errors")).toContainText("Duplicate Scene 2 detected");
  await expect(page.getByTestId("auto-next")).toBeDisabled();
  await page.getByLabel("Scene number for Scene_3.mkv").fill("3");
  await page.getByLabel("Scene number for Scene_3.mkv").press("Enter");
  await expect(page.getByTestId("scan-ok")).toBeVisible();

  await page.getByTestId("auto-next").click();             // -> transition
  await page.getByTestId("auto-tt-fade_black").click();
  await page.getByTestId("auto-next").click();             // -> enhance
  await page.getByTestId("auto-normalize").check();
  await page.getByTestId("auto-next").click();             // -> create
  await expect(page.getByText("Ready to arrange 3 scenes")).toBeVisible();
  await page.screenshot({ path: "test-results/autoedit.png" });
  await page.getByTestId("auto-build").click();

  // Back in Manual Edit with an editable, ordered storyboard
  await expect(page.getByTestId("mode-manual")).toHaveAttribute("aria-checked", "true");
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");
  await expect(page.getByTestId("clip-0")).toContainText("Scene_1.mp4");
  await expect(page.getByTestId("clip-2")).toContainText("Scene_3.mkv");
  await expect(page.getByTestId("transition-0")).toBeVisible();
  // Undo the whole Auto Edit step by step is possible
  await expect(page.getByTestId("undo")).toBeEnabled();
});
