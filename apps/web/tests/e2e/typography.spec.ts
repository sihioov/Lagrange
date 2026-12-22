import { expect, test } from "@playwright/test";

const appOrigin = process.env["PLAYWRIGHT_BASE_URL"] ?? "http://127.0.0.1:33000";
const syntheticApiOrigin = process.env["SYNTHETIC_API_ORIGIN"] ?? "http://127.0.0.1:38182";

test("renders Korean headings and market scores in Pretendard and keeps the page within the viewport", async ({
  page,
  request,
}) => {
  await request.post(`${syntheticApiOrigin}/__test/scenario`, {
    data: { role: "owner", stockBetaRows: 3, stockBetaSeed: "ready" },
  });
  await page.context().addCookies([{ name: "locale", value: "ko", url: appOrigin }]);
  await page.setViewportSize({ height: 900, width: 1440 });
  await page.goto("/stock-beta");

  const scoreSelector = '[data-testid="stock-beta-row-000001.KRX"] [data-metric-key="score"] data';
  const score = page.locator(scoreSelector);
  await expect(page.locator("h1")).toHaveText("종목 신호 베타");
  await expect(score).toBeVisible();
  await expect(score).toHaveCSS("font-variant-numeric", "tabular-nums");
  await page.evaluate(() => document.fonts.ready);

  const session = await page.context().newCDPSession(page);
  await session.send("DOM.enable");
  await session.send("CSS.enable");
  const { root } = await session.send("DOM.getDocument");
  for (const selector of ["h1", scoreSelector]) {
    const { nodeId } = await session.send("DOM.querySelector", { nodeId: root.nodeId, selector });
    const { fonts } = await session.send("CSS.getPlatformFontsForNode", { nodeId });
    expect(fonts.length, selector).toBeGreaterThan(0);
    for (const font of fonts) {
      expect(font.familyName, selector).toMatch(/Pretendard/i);
      expect(font.isCustomFont, selector).toBe(true);
    }
  }
  await session.detach();

  for (const width of [1440, 375]) {
    await page.setViewportSize({ height: 900, width });
    await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();
    const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(pageWidth).toBeLessThanOrEqual(width);
    const mainOverflow = await page
      .getByRole("main")
      .evaluate((el) => el.scrollWidth - el.clientWidth);
    expect(mainOverflow).toBeLessThanOrEqual(1);
  }

  await page.setViewportSize({ height: 720, width: 1440 });
  await page.goto("/admin");
  const panel = page.locator(".route-page-content .state-panel");
  await expect(panel).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  const panelTop = await panel.evaluate((element) => element.getBoundingClientRect().top);
  await page.setViewportSize({ height: 1080, width: 1440 });
  expect(await panel.evaluate((element) => element.getBoundingClientRect().top)).toBeCloseTo(
    panelTop,
    0,
  );
});
