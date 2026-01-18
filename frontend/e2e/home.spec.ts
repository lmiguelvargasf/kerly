import { expect, test } from "@playwright/test";

test.describe("Home Page", () => {
  test("should load and display main elements", async ({ page }) => {
    await page.goto("http://localhost:3000");
    await expect(page).toHaveTitle("Kerly");
    await expect(
      page.getByRole("heading", {
        name: /Find your next meal with confidence\./i,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /Nutrition-first scoring/i }),
    ).toBeVisible();
    await expect(page.getByText(/How it works/i)).toBeVisible();
    await expect(
      page.getByText(/USDA-inspired recommendations/i),
    ).toBeVisible();
  });
});
