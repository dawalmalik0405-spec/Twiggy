import { test, expect } from "@playwright/test";
test("signed out visitors see only the sign in form", async ({ page }) => {
  for (const url of [
    "/",
    "/profile",
    "/orders",
    "/checkout",
    "/cart",
    "/addresses",
    "/?saved=1",
  ]) {
    await page.goto(url);
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
    await expect(page.locator("nav")).toHaveCount(0);
  }
});
test("responsive public screens", async ({ page }) => {
  for (const url of ["/login", "/register"]) {
    await page.goto(url);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const width of [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 850 });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
    }
  }
});
