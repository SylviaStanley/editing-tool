import { defineConfig } from "@playwright/test";
import path from "node:path";
import os from "node:os";

/**
 * End-to-end tests run against the real backend serving the built frontend.
 * Run `npm run build` first. Uses a throwaway library folder and generated test clips.
 */
const tmp = path.join(os.tmpdir(), "clipship-e2e");
const python = process.env.CLIPSHIP_PYTHON ?? (process.platform === "win32" ? "..\\backend\\.venv\\Scripts\\python.exe" : "../backend/.venv/bin/python");

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: 0,
  workers: 1,
  globalSetup: "./e2e/global-setup.ts",
  use: {
    baseURL: "http://127.0.0.1:8799",
    viewport: { width: 1440, height: 900 },
    colorScheme: "dark",
    ...(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {}),
  },
  webServer: {
    command: `"${python}" -m clipship --no-browser`,
    cwd: "../backend",
    url: "http://127.0.0.1:8799/api/health",
    reuseExistingServer: false,
    timeout: 30_000,
    env: {
      CLIPSHIP_PORT: "8799",
      CLIPSHIP_TOKEN: "e2e-token",
      CLIPSHIP_LIBRARY: path.join(tmp, `library-${Date.now()}`),
      CLIPSHIP_BROWSE_ROOTS: path.join(tmp, "clips"),
      // Never real accounts: fake keychain and fake YouTube/Meta endpoints.
      PYTHON_KEYRING_BACKEND: "tests.fakes.MemoryKeyring",
      CLIPSHIP_TEST_TRANSPORT: "tests.fakes:transport",
      CLIPSHIP_PUBLISHING: "1", // publishing is hidden by default; the e2e suite still covers it
    },
  },
});
