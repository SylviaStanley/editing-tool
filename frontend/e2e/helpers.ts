import { expect, type Page } from "@playwright/test";

export async function newProjectWithClips(page: Page, name: string) {
  await page.goto("/");
  await page.getByTestId("new-project").click();
  await page.getByTestId("prompt-input").fill(name);
  await page.getByTestId("prompt-submit").click();
  await expect(page.getByTestId("project-name")).toHaveText(name);
  await page.getByTestId("import-button").click();
  await page.getByRole("button", { name: "Gemini clips" }).click();
  await page.getByTestId("import-folder").click();
  await page.getByRole("button", { name: "OK" }).click(); // broken.mp4 error dialog
  await expect(page.getByTestId("media-grid").locator("li")).toHaveCount(3);
}
