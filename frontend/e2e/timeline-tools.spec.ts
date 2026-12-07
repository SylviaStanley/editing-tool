import { expect, test } from "@playwright/test";
import { newProjectWithClips } from "./helpers";

test("no accidental duplicates, remove clips with X or Delete, clear timeline, remove all media", async ({ page }) => {
  await newProjectWithClips(page, "Tools test");
  await page.getByTestId("add-all-media").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");

  // Adding the same files again is skipped
  await page.getByTestId("add-all-media").click();
  await expect(page.getByText("Those videos are already on the timeline.")).toBeVisible();
  await page.getByTestId("media-Scene_1.mp4").dblclick();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");

  // X on a clip removes it; Undo brings it back
  await page.getByTestId("remove-clip-1").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("2 clips");
  await page.getByTestId("undo").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");

  // Delete key removes the selected clip
  await page.getByTestId("clip-0").click();
  await page.keyboard.press("Delete");
  await expect(page.getByTestId("timeline-summary")).toContainText("2 clips");

  // Timeline ruler labels stay inside the view
  await page.getByTestId("view-timeline").click();
  await expect(page.getByTestId("timeline-view")).toBeVisible();
  await page.getByTestId("view-storyboard").click();

  // Clear timeline (undoable)
  await page.getByTestId("clear-timeline").click();
  await page.getByRole("button", { name: "Clear timeline" }).last().click();
  await expect(page.getByTestId("timeline-summary")).toContainText("0 clips");
  await page.getByTestId("undo").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("2 clips");

  // Remove all media (originals untouched)
  await page.getByTestId("remove-all-media").click();
  await page.getByRole("button", { name: /Remove all 3/ }).click();
  await expect(page.getByTestId("media-grid")).toHaveCount(0);
  await expect(page.getByTestId("timeline-summary")).toContainText("0 clips");
});

test("add several different clips one by one: double-click, drag onto empty storyboard space, + button", async ({ page }) => {
  await newProjectWithClips(page, "Add test");
  await page.getByTestId("media-Scene_1.mp4").dblclick();
  await expect(page.getByTestId("timeline-summary")).toContainText("1 clip ");
  // drag onto the empty area to the right of the first clip
  await page.getByTestId("media-Scene_2.mp4").dragTo(page.getByTestId("storyboard"), { targetPosition: { x: 900, y: 80 } });
  await expect(page.getByTestId("timeline-summary")).toContainText("2 clips");
  await page.getByTestId("add-Scene_3.mkv").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");
  await expect(page.getByTestId("clip-1")).toContainText("Scene_2");
  await expect(page.getByTestId("clip-2")).toContainText("Scene_3");
});

test("transition length: type it, or drag its edge on the timeline; quick preview marks it", async ({ page }) => {
  await newProjectWithClips(page, "Transition test");
  await page.getByTestId("add-all-media").click();
  await page.getByTestId("transition-0").click();
  await page.getByTestId("tt-crossfade").click();
  await page.getByTestId("transition-duration").fill("0.6");
  await page.getByTestId("apply-transition").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("0:05.4");

  await page.getByTestId("view-timeline").click();
  await page.waitForTimeout(500); // let the layout settle before measuring
  const block = page.getByTestId("tl-transition-0");
  await expect(block).toContainText("0.6s");
  const handle = page.getByTestId("tl-transition-right-0");
  const hb = (await handle.boundingBox())!;
  await page.mouse.move(hb.x + hb.width / 2, hb.y + hb.height / 2);
  await page.mouse.down();
  await page.mouse.move(hb.x + 400, hb.y + hb.height / 2, { steps: 8 });
  await page.mouse.up();
  await expect(block).toContainText("0.9s"); // clamped to the maximum for 2 s clips
  await expect(page.getByTestId("timeline-summary")).toContainText("0:05.1");

  // Quick preview marks the transition when the playhead is on it
  await page.getByTestId("view-project").click();
  await page.getByLabel("Seek").fill("2");
  await expect(page.getByTestId("transition-overlay")).toContainText("Crossfade");
});

test("trim by dragging a clip edge on the timeline, split with the S key", async ({ page }) => {
  await newProjectWithClips(page, "Trim test");
  await page.getByTestId("add-all-media").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");
  const before = (await page.getByTestId("timeline-summary").textContent())!;

  await page.getByTestId("view-timeline").click();
  const h = page.getByTestId("trim-right-0");
  const hb = (await h.boundingBox())!;
  await page.mouse.move(hb.x + hb.width / 2, hb.y + hb.height / 2);
  await page.mouse.down();
  await page.mouse.move(hb.x - 80, hb.y + hb.height / 2, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId("timeline-summary")).not.toHaveText(before);
  await page.getByTestId("view-storyboard").click();
  await page.getByTestId("clip-0").click();
  await expect(page.getByTestId("trim-out")).not.toHaveValue("2");

  // S splits the selected clip at the preview playhead
  await page.getByTestId("clip-1").click();
  await page.getByLabel("Seek").fill("1");
  await page.getByLabel("Seek").blur();
  await page.keyboard.press("s");
  await expect(page.getByTestId("timeline-summary")).toContainText("4 clips");
});

test("media: select all, add the selection to the timeline, remove selected", async ({ page }) => {
  await newProjectWithClips(page, "Bulk test");
  await page.getByTestId("media-select-all").click();
  await expect(page.getByTestId("media-bulk-bar")).toContainText("3 selected");
  await page.getByTestId("check-Scene_2.mp4").click();
  await expect(page.getByTestId("media-bulk-bar")).toContainText("2 selected");
  await page.getByTestId("bulk-add").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("2 clips");
  await expect(page.getByTestId("media-bulk-bar")).toHaveCount(0);

  await page.getByTestId("media-Scene_1.mp4").click({ modifiers: ["Shift"] });
  await page.getByTestId("media-Scene_3.mkv").click();
  await expect(page.getByTestId("media-bulk-bar")).toContainText("2 selected");
  await page.getByTestId("bulk-remove").click();
  await page.getByRole("button", { name: "Remove 2" }).click();
  await expect(page.getByTestId("media-Scene_1.mp4")).toHaveCount(0);
  await expect(page.getByTestId("media-Scene_2.mp4")).toBeVisible();
  await expect(page.getByTestId("timeline-summary")).toContainText("0 clips");
});

test("timeline window: click the ruler to move the playhead, zoom in and fit", async ({ page }) => {
  await newProjectWithClips(page, "Ruler test");
  await page.getByTestId("add-all-media").click();
  await page.getByTestId("view-timeline").click();
  const r = (await page.getByTestId("tl-ruler").boundingBox())!;
  await page.mouse.click(r.x + 12 + (r.width - 12) * 0.5, r.y + 5);
  await expect(page.getByTestId("tl-playhead")).toBeVisible();
  await expect(page.getByTestId("timecode")).toContainText("0:03");
  const w0 = (await page.getByTestId("tl-clip-0").boundingBox())!.width;
  await page.getByTestId("tl-zoom-in").click();
  await expect.poll(async () => (await page.getByTestId("tl-clip-0").boundingBox())!.width).toBeGreaterThan(w0 * 1.3);
  await page.getByTestId("tl-fit").click();
  await expect.poll(async () => Math.round((await page.getByTestId("tl-clip-0").boundingBox())!.width)).toBe(Math.round(w0));
});

test("mark a section with I/O, mute it, cut it out; detach audio and edit it on the audio track", async ({ page }) => {
  await newProjectWithClips(page, "Section test");
  await page.getByTestId("add-all-media").click();
  await page.getByTestId("view-timeline").click();
  await page.waitForTimeout(500); // let the layout settle before measuring
  const r = (await page.getByTestId("tl-ruler").boundingBox())!;
  const pps = ((await page.getByTestId("tl-clip-0").boundingBox())!.width + 1) / 2;
  const at = (t: number) => page.mouse.click(r.x + t * pps, r.y + 5);

  // Mute 0.5 s – 1.5 s of the first clip
  await at(0.5);
  await page.keyboard.press("i");
  await at(1.5);
  await page.keyboard.press("o");
  await expect(page.getByTestId("tl-range-bar")).toContainText("Section");
  await page.getByTestId("tl-mute-range").click();
  await expect(page.getByTestId("tl-muted-0-0")).toBeVisible();
  await page.getByTestId("tl-muted-0-0").click();
  await expect(page.getByTestId("tl-muted-0-0")).toHaveCount(0);

  // Cut out 1 s – 3 s (end of clip 1 and start of clip 2) and close the gap
  await at(1);
  await page.keyboard.press("i");
  await at(3);
  await page.keyboard.press("o");
  await page.getByTestId("tl-delete-range").click();
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips · 0:04.0");

  // Detach audio, move it, then delete it
  await page.getByTestId("tl-clip-0").click();
  await page.getByTestId("tl-detach").click();
  const au = page.getByTestId("tl-audio-0");
  await expect(au).toBeVisible();
  const b0 = (await au.boundingBox())!;
  await page.mouse.move(b0.x + b0.width / 2, b0.y + b0.height / 2);
  await page.mouse.down();
  await page.mouse.move(b0.x + b0.width / 2 + pps, b0.y + b0.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect.poll(async () => (await au.boundingBox())!.x).toBeGreaterThan(b0.x + pps * 0.8);
  await page.keyboard.press("Delete");
  await expect(page.getByTestId("tl-audio-0")).toHaveCount(0);
  await expect(page.getByTestId("timeline-summary")).toContainText("3 clips");
});
