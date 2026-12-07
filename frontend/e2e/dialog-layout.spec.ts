import { expect, test } from "@playwright/test";

test("import dialog is centred over the page and wide enough, even in a small window", async ({ page }) => {
  await page.setViewportSize({ width: 1100, height: 760 });
  await page.goto("/");
  await page.getByTestId("new-project").click();
  await page.getByTestId("prompt-input").fill("Layout");
  await page.getByTestId("prompt-submit").click();
  await page.getByTestId("import-button").click();
  const dialog = page.getByRole("dialog", { name: "Import videos" });
  await expect(dialog).toBeVisible();
  const box = (await dialog.boundingBox())!;
  expect(box.width).toBeGreaterThan(600);
  expect(box.x).toBeGreaterThan(100); // not stuck inside the media panel
  await expect(dialog.getByTestId("fs-list").getByRole("button", { name: "Gemini clips" })).toBeVisible();
  await page.screenshot({ path: "test-results/import-dialog.png" });

  // Search filters the list; "Select all" acts on the matches only
  await dialog.getByTestId("fs-list").getByRole("button", { name: "Gemini clips" }).click();
  await expect(dialog.getByRole("checkbox", { name: /Scene_/ })).toHaveCount(3);
  await dialog.getByTestId("fs-search").fill("scene_2");
  await expect(dialog.getByRole("checkbox", { name: /Scene_/ })).toHaveCount(1);
  await dialog.getByTestId("fs-select-all").check();
  await expect(dialog.getByTestId("import-selected")).toHaveText(/Import 1 selected/);
  await dialog.getByTestId("fs-search").fill("zzz");
  await expect(dialog.getByText(/Nothing here matches/)).toBeVisible();
});

test("preview fills its area even before a video is selected", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("new-project").click();
  await page.getByTestId("prompt-input").fill("Empty preview");
  await page.getByTestId("prompt-submit").click();
  const box = (await page.getByTestId("preview").boundingBox())!;
  expect(box.height).toBeGreaterThan(350); // 900px-tall window
});
