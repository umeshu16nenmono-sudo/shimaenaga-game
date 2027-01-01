// Chromium起動検査（第4段階）。
//
// 目的は「約85MBの単一HTMLがChromiumで起動し、致命的な実行時エラーなく
// 初期表示に到達するか」の確認だけである。プレイ・セーブ・操作の検証ではない。
//
// 判定方針:
// - pageerror（未処理例外）はFAIL。
// - console.error / console.warn はWARNとして記録するだけで、初回は失敗にしない。
//   外部フォント等の通信失敗や意図的な警告を拾う可能性があるため。
// - 同一オリジンのHTTPエラー（404等）はFAIL。外部通信のエラーはWARN記録のみ。
// - Service Workerは既存の登録処理がある場合のみ、登録とactive状態を確認する。
//   再読み込みはしない。現行sw.jsはactivate時に古いキャッシュを削除し、
//   fetch時にGETをキャッシュするため、この検査はテスト専用環境でのみ実行する。
// - 各テストは新規の非永続BrowserContextで実行される。storageState・実セーブ・
//   実バックアップは使わず、セーブデータを成果物に出力しない。

const { test, expect } = require('@playwright/test');

const BASE = 'http://127.0.0.1:4173';

// ページを開き、エラー類を分類して収集する。
function collect(page) {
  const bag = {
    pageErrors: [],
    consoleErrors: [],
    consoleWarns: [],
    sameOriginHttpErrors: [],
    externalHttpErrors: [],
    requestFailures: [],
  };
  page.on('pageerror', (err) => {
    bag.pageErrors.push(String(err && err.message ? err.message : err));
  });
  page.on('console', (msg) => {
    const type = msg.type();
    if (type === 'error') bag.consoleErrors.push(msg.text());
    else if (type === 'warning') bag.consoleWarns.push(msg.text());
  });
  page.on('response', (res) => {
    const status = res.status();
    if (status < 400) return;
    const url = res.url();
    const entry = `${status} ${url}`;
    if (url.startsWith(BASE)) bag.sameOriginHttpErrors.push(entry);
    else bag.externalHttpErrors.push(entry);
  });
  page.on('requestfailed', (req) => {
    const failure = req.failure();
    bag.requestFailures.push(
      `${req.url()} (${failure ? failure.errorText : 'unknown'})`
    );
  });
  return bag;
}

function reportWarns(testInfo, bag) {
  const lines = [];
  for (const e of bag.consoleErrors) lines.push(`WARN console.error: ${e}`);
  for (const w of bag.consoleWarns) lines.push(`WARN console.warn: ${w}`);
  for (const e of bag.externalHttpErrors)
    lines.push(`WARN external HTTP error: ${e}`);
  for (const e of bag.requestFailures)
    lines.push(`WARN request failed: ${e}`);
  if (lines.length > 0) {
    console.log(lines.join('\n'));
    testInfo.annotations.push({
      type: 'warn',
      description: lines.join('\n'),
    });
  }
}

test('index.htmlが起動し初期表示に到達する', async ({ page }, testInfo) => {
  const bag = collect(page);

  const response = await page.goto('/index.html', {
    waitUntil: 'domcontentloaded',
  });
  expect(response, 'index.htmlの応答があること').not.toBeNull();
  expect(response.status(), 'index.htmlがHTTP 200であること').toBe(200);

  // bodyが表示されること。
  await expect(page.locator('body')).toBeVisible();

  // readyStateがinteractive以上に進んでいること。
  const readyState = await page.evaluate(() => document.readyState);
  expect(['interactive', 'complete']).toContain(readyState);

  // 初期表示要素（ヘッダー）が出ていること。
  await expect(page.locator('header.top')).toBeVisible();

  // 起動直後の非同期処理で出る未処理例外を拾うため、少しだけ待つ。
  // networkidleは必須にしない。
  await page.waitForTimeout(5000);

  reportWarns(testInfo, bag);
  expect(
    bag.sameOriginHttpErrors,
    `同一オリジンのHTTPエラー: ${bag.sameOriginHttpErrors.join(', ')}`
  ).toEqual([]);
  expect(
    bag.pageErrors,
    `未処理例外(pageerror): ${bag.pageErrors.join(' | ')}`
  ).toEqual([]);
});

test('manifestが取得できJSONとして解析できる', async ({ page }, testInfo) => {
  const bag = collect(page);

  await page.goto('/index.html', { waitUntil: 'domcontentloaded' });

  const href = await page.evaluate(() => {
    const link = document.querySelector('link[rel="manifest"]');
    return link ? link.getAttribute('href') : null;
  });
  expect(href, 'manifestのlink要素があること').toBeTruthy();

  const manifestUrl = new URL(href, `${BASE}/index.html`).toString();
  const res = await page.request.get(manifestUrl);
  expect(res.status(), 'manifestがHTTP 200であること').toBe(200);

  const body = await res.text();
  let parsed = null;
  expect(() => {
    parsed = JSON.parse(body);
  }, 'manifestがJSONとして解析できること').not.toThrow();
  expect(parsed.name || parsed.short_name).toBeTruthy();

  reportWarns(testInfo, bag);
  expect(
    bag.pageErrors,
    `未処理例外(pageerror): ${bag.pageErrors.join(' | ')}`
  ).toEqual([]);
});

test('Service Workerが登録されactiveになる', async ({ page }, testInfo) => {
  const bag = collect(page);

  await page.goto('/index.html', { waitUntil: 'domcontentloaded' });

  // 既存の登録処理がある場合のみ確認する。登録処理が無ければこの検査は
  // 対象外として記録し、推測で登録処理を追加したりはしない。
  // 再読み込みはしない。
  const result = await page.evaluate(async () => {
    if (!('serviceWorker' in navigator)) {
      return { supported: false };
    }
    const timeout = new Promise((resolve) =>
      setTimeout(() => resolve(null), 60000)
    );
    const registration = await Promise.race([
      navigator.serviceWorker.ready,
      timeout,
    ]);
    if (!registration) {
      const existing = await navigator.serviceWorker.getRegistration();
      return {
        supported: true,
        registered: Boolean(existing),
        active: Boolean(existing && existing.active),
        scope: existing ? existing.scope : null,
      };
    }
    return {
      supported: true,
      registered: true,
      active: Boolean(registration.active),
      scope: registration.scope,
    };
  });

  console.log(`Service Worker状態: ${JSON.stringify(result)}`);
  testInfo.annotations.push({
    type: 'service-worker',
    description: JSON.stringify(result),
  });

  expect(result.supported, 'Service Worker対応環境であること').toBe(true);
  expect(result.registered, 'Service Workerが登録されていること').toBe(true);
  expect(result.active, 'Service Workerがactiveであること').toBe(true);

  reportWarns(testInfo, bag);
  expect(
    bag.pageErrors,
    `未処理例外(pageerror): ${bag.pageErrors.join(' | ')}`
  ).toEqual([]);
});

for (const viewport of [
  { width: 390, height: 844 },
  { width: 768, height: 1024 },
  { width: 1280, height: 800 },
]) {
  test(`viewport ${viewport.width}x${viewport.height} でクラッシュしない`, async ({
    page,
  }, testInfo) => {
    const bag = collect(page);
    await page.setViewportSize(viewport);

    const response = await page.goto('/index.html', {
      waitUntil: 'domcontentloaded',
    });
    expect(response.status()).toBe(200);
    await expect(page.locator('body')).toBeVisible();
    await page.waitForTimeout(3000);

    reportWarns(testInfo, bag);
    expect(
      bag.pageErrors,
      `未処理例外(pageerror): ${bag.pageErrors.join(' | ')}`
    ).toEqual([]);
  });
}
