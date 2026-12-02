import assert from "node:assert/strict";
import { chromium } from "playwright";

const input = JSON.parse(await new Promise((resolve, reject) => {
  let text = "";
  process.stdin.setEncoding("utf8").on("data", chunk => { text += chunk; });
  process.stdin.on("end", () => resolve(text)).on("error", reject);
}));
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 960 } });
  await page.context().addCookies([
    { name: "__Host-lagrange_session", value: input.cookie, domain: new URL(input.origin).hostname, path: "/", secure: true, httpOnly: true },
    { name: "locale", value: "ko", url: input.origin },
  ]);
  await page.goto(input.origin);
  await page.waitForURL("**/invited-etf");
  await page.getByRole("listitem").getByText(input.publication.targets[0].symbol).first().waitFor();
  const rows = page.getByTestId("invited-etf-results").locator("tbody tr");
  const number = (value) => (value > 0 ? "+" : "") + new Intl.NumberFormat("ko-KR", {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(value) + "%";
  async function compare(row, expected) {
    const cells = await row.locator("th, td").allTextContents();
    for (const date of [expected.start_date, expected.end_date]) assert(cells.some(cell => cell.includes(date)));
    assert(cells.includes(number(expected.total_return_pct)));
    assert(cells.includes(number(expected.max_drawdown_pct)));
  }
  await compare(rows.first(), input.publication.baseline);
  await page.locator("#invited-etf-start-date").fill(input.result.start_date);
  await page.locator("#invited-etf-end-date").fill(input.result.end_date);
  const posted = page.waitForResponse(response => response.request().method() === "POST" &&
    response.url().endsWith("/runs") && response.status() < 300);
  await page.locator("form button[type=submit]").click();
  await posted;
  await rows.nth(1).waitFor();
  await compare(rows.nth(1), input.result);
  await page.screenshot({ path: process.env.INVITED_QA_SCREENSHOT, fullPage: true });
  console.log("INVITED_ETF browser: signed-in landing, baseline and period rerun match worker results");
} finally {
  await browser.close();
}
