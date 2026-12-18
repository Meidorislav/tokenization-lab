import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'e2e',
  timeout: 90000,
  workers: 1,
  expect: { timeout: 12000 },
  use: {
    baseURL: process.env.LAB_URL ?? 'http://127.0.0.1:8080',
    channel: process.env.LAB_BROWSER,
    viewport: { width: 1440, height: 960 },
    trace: 'retain-on-failure',
  },
})
