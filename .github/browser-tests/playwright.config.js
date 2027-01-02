// Playwright Chromium起動検査（第4段階）の設定。
// 約85MBの単一HTMLを読み込むため、タイムアウトは長めに取る。
// networkidle は必須にしない（外部フォント等の通信で待ち続けないため）。
const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testDir: '.',
  testMatch: 'smoke.spec.js',
  // 並列実行しない。85MBのページを複数同時に開くとメモリを圧迫するため。
  workers: 1,
  fullyParallel: false,
  // 1テストあたり300秒、全体で480秒まで。
  timeout: 300 * 1000,
  globalTimeout: 480 * 1000,
  expect: {
    timeout: 30 * 1000,
  },
  reporter: [['list']],
  outputDir: 'test-results',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    // ページ遷移は180秒まで待つ。
    navigationTimeout: 180 * 1000,
    actionTimeout: 30 * 1000,
    // screenshotは失敗時のみ。video/traceは無効（容量とセーブ情報の混入防止）。
    screenshot: 'only-on-failure',
    video: 'off',
    trace: 'off',
    // storageStateは使わない。各テストは新規の非永続BrowserContextで実行され、
    // 実セーブ・実バックアップには触れない。終了後に破棄される。
  },
  webServer: {
    // リポジトリルート（.github/browser-tests から ../..）を配信する。
    // file:// ではService Workerもmanifestも正しく扱えないため使わない。
    command:
      'python3 -m http.server 4173 --bind 127.0.0.1 --directory ../..',
    url: 'http://127.0.0.1:4173/index.html',
    reuseExistingServer: false,
    timeout: 60 * 1000,
  },
  projects: [
    {
      name: 'chromium',
      use: { browserName: 'chromium' },
    },
  ],
});
