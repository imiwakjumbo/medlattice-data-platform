import { expect, Page, test } from "@playwright/test";
import path from "node:path";
import fs from "node:fs";

const FIXTURES = path.resolve(__dirname, "../../fixtures");
const SHOTS = process.env.SCREENSHOT_DIR ? path.resolve(process.env.SCREENSHOT_DIR) : null;
const PASSWORDS: Record<string, string> = {
  demo_engineer: "Engine-Pass-123456",
  demo_analyst: "Analyst-Pass-123456",
  demo_reviewer: "Reviewer-Pass-123456",
};

async function capture(page: Page, name: string) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

async function signIn(page: Page, username: keyof typeof PASSWORDS | string) {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(PASSWORDS[username]);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

async function uploadFixture(page: Page, file: string, label: string) {
  await page.getByRole("link", { name: "Imports", exact: true }).click();
  await page.getByLabel("Label (optional)").fill(label);
  await page.getByLabel("Synthetic dataset file").setInputFiles(path.join(FIXTURES, file));
  await page.getByRole("button", { name: "Upload and validate" }).click();
  const status = page.getByRole("status").filter({ hasText: "Run created" });
  await expect(status).toBeVisible();
  await capture(page, "02-imports");
  await status.getByRole("link", { name: "Open run detail" }).click();
}

test.describe("MedLattice primary journey (synthetic data)", () => {
  test("upload → review → publish → analytics → FHIR export", async ({ page }) => {
    await signIn(page, "demo_engineer");
    await capture(page, "01-overview-empty");

    await uploadFixture(page, "csv/fixture_seeded_defects.csv", "Seeded defects fixture");
    await expect(page.getByRole("heading", { name: "Seeded defects fixture" })).toBeVisible();
    await expect(page.getByText("Review required", { exact: true })).toBeVisible();
    await expect(page.getByText("Raw records").locator("..").getByText("44")).toBeVisible();
    await capture(page, "03-run-detail");

    await page.getByRole("link", { name: /record\(s\) awaiting review/ }).click();
    await expect(page.getByRole("heading", { name: "Quality findings" })).toBeVisible();
    await expect(page.getByRole("cell", { name: /DQ-002/ })).toBeVisible();  // filtered to the review queue
    await expect(page.getByRole("cell", { name: /DQ-007/ })).toHaveCount(0);
    await page.getByLabel("Disposition").selectOption("");
    await expect(page.getByRole("cell", { name: /DQ-007/ })).toBeVisible();
    await expect(page.getByRole("cell", { name: /DQ-009/ })).toBeVisible();  // dataset-level unknown-column finding
    await capture(page, "04-findings");

    await page.getByRole("link", { name: "Review" }).first().click();
    await expect(page.getByRole("heading", { name: "Review decision" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Source row" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Normalized preview" })).toBeVisible();
    await capture(page, "05-review-decision");
    await page.getByRole("radio", { name: /^Reject/ }).check();
    await page.getByLabel(/Justification/).fill("Earlier row has the consistent value; this identifier conflicts");
    await page.getByRole("button", { name: "Continue" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("button", { name: "Confirm reject" }).click();
    await expect(page.getByText("Decision recorded")).toBeVisible();

    await page.goto(page.url().replace(/\/findings\/.*$/, ""));
    await page.getByRole("button", { name: "Publish snapshot" }).click();
    await expect(page.getByText(/Published as/)).toBeVisible();
    await capture(page, "06-run-published");

    await page.getByRole("link", { name: "Open analytics" }).click();
    await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible();
    await expect(page.getByText("Sample-data notice")).toBeVisible();
    await expect(page.getByText("Validity")).toBeVisible();
    await expect(page.getByText("44").first()).toBeVisible();
    await capture(page, "07-analytics");
    const csv = await page.request.get(`/api/v1/runs/${new URL(page.url()).searchParams.get("run_id")}/quality-report?format=csv`, {
      headers: { Authorization: `Bearer ${await page.evaluate(() => sessionStorage.getItem("medlattice.session"))}` },
    });
    expect(csv.ok()).toBeTruthy();
    expect((await csv.body()).toString()).toContain("metric,validity");

    await page.getByRole("link", { name: "Approved Data & FHIR", exact: true }).click();
    await expect(page.getByRole("heading", { name: /FHIR explorer/i })).toBeVisible();
    await page.getByRole("button").filter({ hasText: "Observation" }).first().click();
    await expect(page.getByText("Observation JSON preview")).toBeVisible();
    await expect(page.getByText(/"resourceType": "Observation"/)).toBeVisible();
    await capture(page, "08-fhir-explorer");

    await page.getByRole("link", { name: "Help & Methodology", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Help & methodology" })).toBeVisible();
    await capture(page, "10-methodology");

    await page.getByRole("link", { name: "Overview", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Record dispositions" })).toBeVisible();
    await expect(page.getByRole("table", { name: "Record dispositions" })).toContainText("Total processed");
    await capture(page, "11-overview-populated");
  });

  test("idempotent re-upload replays the same run", async ({ page }) => {
    await signIn(page, "demo_engineer");
    await page.getByRole("link", { name: "Imports", exact: true }).click();
    await page.getByLabel("Synthetic dataset file").setInputFiles(path.join(FIXTURES, "csv/fixture_clean.csv"));
    await page.getByRole("button", { name: "Upload and validate" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Run created" })).toBeVisible();
    await page.getByLabel("Synthetic dataset file").setInputFiles(path.join(FIXTURES, "csv/fixture_clean.csv"));
    await page.getByRole("button", { name: "Upload and validate" }).click();
    await expect(page.getByRole("status").filter({ hasText: "idempotent replay" })).toBeVisible();
    const runs = await page.request.get("/api/v1/imports", {
      headers: { Authorization: `Bearer ${await page.evaluate(() => sessionStorage.getItem("medlattice.session"))}` },
    });
    const body = await runs.json();
    expect(body.items.filter((r: { original_filename: string }) => r.original_filename === "fixture_clean.csv")).toHaveLength(1);
  });
});

test.describe("Keyboard and accessibility", () => {
  test("E-KB-01 sign in with keyboard only and reach the overview", async ({ page }) => {
    await page.goto("/login");
    await page.keyboard.press("Tab");
    await expect(page.getByLabel("Username")).toBeFocused();
    await page.keyboard.type("demo_engineer");
    await page.keyboard.press("Tab");
    await page.keyboard.type("Engine-Pass-123456");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  });

  test("E-KB-02 skip link, sidebar focus and synthetic indicator", async ({ page }) => {
    await signIn(page, "demo_engineer");
    await expect(page.getByText(/Demo · Synthetic data/)).toBeVisible();
    await page.keyboard.press("Control+Home");
    await page.keyboard.press("Tab");
    const active = await page.evaluate(() => document.activeElement?.textContent ?? "");
    expect(active).toMatch(/Skip to main content/);
    await page.keyboard.press("Enter");
    await expect(page.getByRole("main")).toBeFocused();
    await page.getByRole("link", { name: "Analytics", exact: true }).focus();
    const outline = await page.getByRole("link", { name: "Analytics", exact: true }).evaluate((el) => getComputedStyle(el).outlineStyle);
    expect(outline).not.toBe("none");
  });

  test("E-KB-03 upload validation feedback is announced", async ({ page }) => {
    await signIn(page, "demo_engineer");
    await page.getByRole("link", { name: "Imports", exact: true }).click();
    await page.getByLabel("Synthetic dataset file").setInputFiles(path.join(FIXTURES, "README.md"));
    await expect(page.getByRole("alert").filter({ hasText: "Only .csv and .json files are accepted" })).toBeVisible();
    await page.getByLabel("Synthetic dataset file").setInputFiles(path.join(FIXTURES, "csv/fixture_bad_schema.csv"));
    await page.getByRole("button", { name: "Upload and validate" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Upload rejected" })).toBeVisible();
    await expect(page.getByRole("alert").filter({ hasText: "header.recorded_at" })).toBeVisible();
  });
});

test.describe("Role-restricted navigation", () => {
  test("analyst sees published data only and no imports or audit", async ({ page }) => {
    await signIn(page, "demo_analyst");
    await expect(page.getByRole("link", { name: "Imports", exact: true })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Audit", exact: true })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Validation Queue", exact: true })).toHaveCount(0);
    await expect(page.getByRole("link", { name: "Approved Data & FHIR", exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Analytics", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Analytics" })).toBeVisible();
  });

  test("reviewer sees the audit trail, all actors, and cannot import", async ({ page }) => {
    await signIn(page, "demo_reviewer");
    await page.getByRole("link", { name: "Audit", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Audit trail" })).toBeVisible();
    await expect(page.getByText("All actors (reviewer)")).toBeVisible();
    await expect(page.getByText("auth.login").first()).toBeVisible();
    await capture(page, "09-audit");
    await page.getByRole("link", { name: "Imports", exact: true }).click();
    await expect(page.getByText(/cannot import datasets/)).toBeVisible();
    await expect(page.getByLabel("Synthetic dataset file")).toHaveCount(0);
  });
});
