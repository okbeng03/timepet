import { defineConfig, devices } from '@playwright/test';

/** E2E 使用独立端口，避免与本机其他 dev server 冲突。 */
const E2E_PORT = 5199;
const E2E_URL = `http://localhost:${E2E_PORT}`;

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: E2E_URL,
    viewport: { width: 800, height: 480 },
    // 使用系统 Chrome（沙箱/CI 无预下载浏览器时也可运行）
    channel: 'chrome',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'kiosk-800x480',
      use: { ...devices['Desktop Chrome'], viewport: { width: 800, height: 480 } },
    },
  ],
  webServer: {
    command: `npm run dev -- --port ${E2E_PORT} --strictPort`,
    url: E2E_URL,
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
