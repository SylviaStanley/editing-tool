/** Feature switches set by the backend in index.html (see CLIPSHIP_PUBLISHING). */
const raw = document.querySelector<HTMLMetaElement>('meta[name="clipship-features"]')?.content ?? "";
const list = raw.startsWith("__") ? [] : raw.split(",").map((s) => s.trim());

export const features = {
  publishing: list.includes("publishing"),
};
