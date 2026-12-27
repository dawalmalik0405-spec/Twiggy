import { expect, test } from "@playwright/test";

test("invalid credentials stay in the browser", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && !r.url().endsWith("/auth/refresh"))
      requests.push(r.url());
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter a valid email")).toBeVisible();
  await page.getByRole("link", { name: "Create account" }).click();
  await page
    .getByRole("button", { name: "Show Password", exact: true })
    .click();
  await expect(page.locator("#password")).toHaveAttribute("type", "text");
  await page.locator("#confirm").fill("mismatch");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Passwords must match")).toBeVisible();
  expect(requests).toEqual([]);
});
