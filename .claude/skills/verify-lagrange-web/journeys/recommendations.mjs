// Journey: member configures Relative momentum, generates a recommendation,
// watches the submitted run complete, and re-reads it from history.
// Recipe and selectors: ../features/recommendations.md
import { expect, runJourney } from "../scripts/lib.mjs";

const SUBMITTED_RUN = "00000000-0000-4000-8000-000000000202";
const EARLIER_RUN = "00000000-0000-4000-8000-000000000201";

await runJourney("recommendations", { locale: "en" }, async ({ page, step, capture, scenario }) => {
  await scenario({ entitlement: "active", exclusions: "present", recommendation: "fresh" });

  await step("open strategies", async () => {
    await page.goto("/strategies");
    await expect(page.getByRole("form", { name: "Configure Relative momentum" })).toBeVisible();
  });

  await step("save strategy configuration", async () => {
    const configuration = page.getByRole("form", { name: "Configure Relative momentum" });
    await configuration.getByLabel("Lookback months").fill("12");
    await configuration.getByLabel("Top holdings").fill("3");
    await configuration.getByRole("button", { name: "Save strategy configuration" }).click();
    await expect(page.getByRole("status")).toContainText("Configuration saved");
  });
  await capture("configuration-saved");

  const report = page.getByRole("region", { name: "Strategy-based proposal" });
  await step("open recommendations from the nav", async () => {
    await page.getByRole("link", { name: "Recommendations" }).click();
    await expect(report.getByText("069500.KRX")).toBeVisible();
    await expect(report).toContainText("Synthetic QA data");
  });
  await capture("recommendations-before-run", report);

  await step("generate a strategy proposal", async () => {
    const runForm = page.getByRole("form", { name: "Generate recommendation" });
    await expect(runForm.getByLabel("Strategy configuration")).toHaveValue(
      "00000000-0000-4000-8000-000000000101",
    );
    await runForm.getByLabel("As-of date").fill("2026-01-31");
    await runForm.getByRole("button", { name: "Generate strategy proposal" }).click();
    const runSection = page.getByRole("region", { name: "Generate recommendation" });
    await expect(
      runSection.getByRole("status", { name: "Recommendation is in progress" }),
    ).toContainText("Recommendation is in progress");
  });
  await capture("run-in-progress");

  await step("submitted run completes", async () => {
    await expect(
      report
        .getByRole("table", { name: "Selected instruments and target weights" })
        .getByText("132030.KRX"),
    ).toBeVisible();
    await expect(page.getByRole("status", { name: "Recommendation is in progress" })).toHaveCount(0);
  });
  await capture("run-completed", report);

  await step("reload shows the submitted run in history", async () => {
    await page.goto("/recommendations");
    const history = page.getByRole("region", { name: "Recommendation history" });
    await expect(history.getByRole("link", { name: SUBMITTED_RUN })).toBeVisible();
    await expect(history.getByRole("link", { name: EARLIER_RUN })).toBeVisible();
  });
  await capture("history-after-reload", page.getByRole("region", { name: "Recommendation history" }));

  await step("open an earlier run from history", async () => {
    const history = page.getByRole("region", { name: "Recommendation history" });
    await history.getByRole("link", { name: EARLIER_RUN }).click();
    await expect(page).toHaveURL(new RegExp(`run_id=${EARLIER_RUN}`));
    await expect(report.getByText("069500.KRX")).toBeVisible();
  });
  await capture("earlier-run-opened");
});
