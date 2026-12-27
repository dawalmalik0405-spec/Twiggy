import { test, expect, type Page } from "@playwright/test";
import { createHash, randomUUID } from "node:crypto";

const api = process.env.VITE_API_URL + "/auth/";
const password = randomUUID();
const email = "browser@example.com";
test.describe.configure({ mode: "serial" });
test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/**", (route) =>
    route.request().url().startsWith(api) ? route.continue() : route.abort(),
  );
});
async function signIn(page: Page, path = "/") {
  await page.goto(path);
  await page.getByLabel("Email").fill(email);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(
    page.getByRole("button", { name: "Profile menu" }),
  ).toBeVisible();
}
test("register, sign in, refresh, display account, logout and block Back", async ({
  page,
  context,
}) => {
  test.setTimeout(90000);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByText("Create account", { exact: true }).click();
  await page.getByLabel("Full name").fill("Browser Test");
  await page.getByLabel("Email").fill("Browser@example.com");
  await page.locator("#password").fill(password);
  await page.locator("#confirm").fill(password);
  await page.getByLabel("City").selectOption("Delhi");
  const pending = page.waitForResponse(
    (r) => r.url() === api + "register" && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Create account" }).click();
  const response = await pending;
  expect(response.status()).toBe(201);
  expect(Object.keys(response.request().postDataJSON()).sort()).toEqual([
    "city",
    "email",
    "name",
    "password",
  ]);
  await expect(page.getByText(/Account created/)).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveValue(email);
  await expect(page.locator("#password")).toHaveValue("");
  await page.locator("#password").fill(randomUUID());
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText("Incorrect");
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.locator(".cards .card").first()).toBeVisible();
  const cookie = (await context.cookies()).find(
    (c) => c.name === "twiggy_refresh",
  )!;
  expect(cookie.httpOnly).toBe(true);
  await page.reload();
  const menu = page.getByRole("button", { name: "Profile menu" });
  await menu.click();
  await expect(page.getByText(email)).toBeVisible();
  expect(
    (await context.cookies()).find((c) => c.name === "twiggy_refresh")
      ?.value !== cookie.value,
  ).toBe(true);
  const profileResponse = page.waitForResponse(
    (r) =>
      r.url() === process.env.VITE_API_URL + "/profile" &&
      r.request().method() === "GET",
  );
  await page.getByText("My account").click();
  expect((await profileResponse).status()).toBe(200);
  await expect(page.getByLabel("Full name")).toHaveValue("Browser Test");
  await expect(page.getByLabel("Full name")).not.toBeEditable();
  await expect(page.getByText("Not confirmed")).toBeVisible();
  await expect(page.getByText("₹500", { exact: true })).toBeVisible();
  await expect(page.getByText("No saved addresses.")).toBeVisible();
  await menu.click();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  const tab = await context.newPage();
  await tab.goto("/orders");
  await expect(tab.getByText("Your orders")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 850 });
  await menu.click();
  await page.screenshot({ path: "test-results/dropdown.png" });
  await page.locator(".profile-menu").getByText("Log out").click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(tab).toHaveURL(/\/login$/);
  await tab.close();
  await page.goBack();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await expect(menu).toHaveCount(0);
  expect(
    (await context.cookies()).some((c) => c.name === "twiggy_refresh"),
  ).toBe(false);
});
test("approve an MCP connection from the Twiggy consent screen", async ({
  page,
  request,
}) => {
  const origin = new URL(api).origin;
  const redirect_uri = "http://127.0.0.1:5189/oauth/callback";
  const registration = await request.post(origin + "/register", {
    data: {
      redirect_uris: [redirect_uri],
      token_endpoint_auth_method: "none",
      grant_types: ["authorization_code", "refresh_token"],
      scope: "twiggy",
    },
  });
  expect(registration.status()).toBe(201);
  const { client_id } = await registration.json();
  const state = randomUUID();
  const code_verifier = randomUUID() + randomUUID();
  const resource = origin + "/mcp";
  const params = new URLSearchParams({
    client_id,
    state,
    resource,
    redirect_uri,
    response_type: "code",
    code_challenge_method: "S256",
    code_challenge: createHash("sha256")
      .update(code_verifier)
      .digest("base64url"),
  });
  await page.route(redirect_uri + "?*", (route) =>
    route.fulfill({ body: "Connected" }),
  );
  await page.goto(origin + "/authorize?" + params);
  await expect(page.getByText(redirect_uri)).toBeVisible();
  await page.getByLabel("Twiggy email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in and allow access" }).click();
  await page.waitForURL(redirect_uri + "?*");
  const query = new URL(page.url()).searchParams;
  expect(query.get("state")).toBe(state);
  const token = await request.post(origin + "/token", {
    form: {
      client_id,
      redirect_uri,
      resource,
      code_verifier,
      grant_type: "authorization_code",
      code: query.get("code")!,
    },
  });
  expect(token.status()).toBe(200);
  expect((await token.json()).refresh_token).toBeFalsy();
});

test("reject duplicate and return to a protected link", async ({ page }) => {
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Browser Test");
  await page.getByLabel("Email").fill(email);
  await page.locator("#password").fill(password);
  await page.locator("#confirm").fill(password);
  await page.getByLabel("City").selectOption("Delhi");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("alert")).toContainText("already registered");
  await signIn(page, "/orders");
  await expect(page).toHaveURL(/\/orders$/);
  await page.goto("/login");
  await expect(
    page.getByRole("button", { name: "Profile menu" }),
  ).toBeVisible();
  await page.goto("/profile");
  await page.getByText("Log out", { exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
});
test("food choices and address checks", async ({ page }) => {
  await signIn(page);
  await page.goto("/profile");
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Full name").fill("Discard me");
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByLabel("Full name")).toHaveValue("Browser Test");
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Full name").fill("Updated Customer");
  await page.getByLabel("Mobile number").fill("9876543210");
  await page.getByRole("combobox", { name: "City" }).selectOption("Pune");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await page.getByRole("button", { name: "Profile menu" }).click();
  await expect(page.locator(".account-popover")).toContainText(
    "Updated Customer",
  );
  await page.reload();
  await expect(page.getByLabel("Mobile number")).toHaveValue("9876543210");
  await page.goto("/onboarding");
  await page.getByText("Save preferences").click();
  await expect(page.getByText("Choose a diet")).toBeVisible();
  await page.getByLabel("Jain").check();
  await page.getByLabel("Peanut").check();
  await page.getByText("₹300", { exact: true }).click();
  await expect(page.getByLabel("Amount in rupees")).toHaveValue("300");
  await page.getByText("Save preferences").click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Jain")).toBeChecked();
  await expect(page.getByLabel("Peanut")).toBeChecked();
  await expect(page.getByLabel("Amount in rupees")).toHaveValue("300");
  await page.getByLabel("Peanut").uncheck();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByLabel("Peanut")).toBeChecked();
  const addresses = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/addresses") &&
      response.request().method() === "GET",
  );
  await page.getByRole("link", { name: "Delivery addresses" }).click();
  expect((await addresses).status()).toBe(200);
  await expect(page.getByText("No saved addresses.")).toBeVisible();
  await page.getByLabel("Latitude").fill("91");
  await page.getByText("Check details").click();
  await expect(page.getByText(/six-digit PIN/)).toBeVisible();
  await expect(page.getByText(/Enter a coordinate/)).toHaveCount(2);
  await expect(
    page.getByRole("button", { name: "Save address" }),
  ).toBeDisabled();
});
test("order routes require data", async ({ page }) => {
  await signIn(page);
  await page.goto("/cart");
  await expect(page.getByText("Proceed to checkout")).toBeDisabled();
  await page.goto("/checkout");
  await expect(page.getByText(/You need a nonempty cart/)).toBeVisible();
  await expect(page.getByText("Review order")).toHaveCount(0);
  await page.goto("/orders/unknown/success");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Order unavailable",
  );
  await page.goto("/unknown");
  await expect(page.getByText("Page not found")).toBeVisible();
});
test("screen layout and navigation", async ({ page }) => {
  test.setTimeout(120000);
  await signIn(page);
  for (const path of [
    "profile",
    "onboarding",
    "addresses",
    "cart",
    "checkout",
    "orders",
  ]) {
    await page.goto("/" + path);
    if (path === "profile")
      await expect(page.getByLabel("Full name")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const width of [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 870 });
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        path + " at " + width,
      ).toBe(true);
      if (
        (width === 390 || width === 1280) &&
        ["profile", "onboarding", "addresses"].includes(path)
      )
        await page.screenshot({
          path: "test-results/" + path + width + ".png",
          fullPage: true,
        });
    }
  }
});
test("responsive preview", async ({ page }) => {
  test.setTimeout(90000);
  await signIn(page);
  await expect(page.locator(".cards .card").first()).toBeVisible();
  for (const width of [320, 375, 390, 430, 768, 1024, 1280, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    if (width === 390 || width === 1280)
      await page.screenshot({ path: "test-results/home" + width + ".png" });
  }
});

test("cart drawer and favourites", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("textbox", { name: "Search" })).toBeEnabled();
  await expect(page.locator(".cards .card").first()).toBeVisible();
  await page.getByText("Favourites", { exact: true }).click();
  await expect(page.getByText(/Tap the heart/)).toBeVisible();
  await page.getByRole("button", { name: "Cart" }).click();
  await expect(page.getByRole("dialog")).toContainText("Your cart is empty");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByText("Explore", { exact: true }).click();
  await expect(page.locator(".cards .card").first()).toBeVisible();
});

test("save, order, track, cancel and reorder with the real catalogue", async ({
  page,
}) => {
  test.setTimeout(120000);
  await signIn(page, "/?city=Pune&open=1&cheap=1");
  const first = page.locator(".cards .card").first();
  const search = page.getByRole("textbox", { name: "Search" });
  const restaurantName = await first.locator("h3").innerText();
  await search.fill(restaurantName);
  await expect(
    page.getByRole("heading", { name: /Matching dishes/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Clear search", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: /Restaurants in Pune/ }),
  ).toBeVisible();
  await first.getByRole("button", { name: /^Save / }).click();
  await expect(first.getByRole("button")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await first.getByRole("link").click();
  const dish = page
    .locator(".dish")
    .filter({ has: page.locator("button.pill:enabled") })
    .first();
  await dish.getByRole("button", { name: /^Save / }).click();
  await expect(
    dish.getByRole("button", { name: /from favourites/ }),
  ).toBeVisible();
  await dish.getByText("Add +").click();
  await expect(page.locator(".step").first()).toBeVisible();
  await page.goto("/?saved=1");
  await expect(page.getByText("Saved restaurants")).toBeVisible();
  await expect(page.getByText("Saved dishes")).toBeVisible();
  await page.locator(".cards .card button").first().click();
  await expect(page.getByText("Saved restaurants")).toHaveCount(0);
  await page.goto("/cart");
  page.on("dialog", acceptBudget);
  function acceptBudget(dialog: import("@playwright/test").Dialog) {
    return dialog.message().includes("Raise the budget")
      ? dialog.accept()
      : dialog.dismiss();
  }
  await page.getByRole("button", { name: /Add one/ }).click();
  await expect(page.locator(".step")).toContainText("2");
  await page.reload();
  await expect(page.locator(".step")).toContainText("2");
  await page.getByRole("button", { name: /Remove one/ }).click();
  await expect(page.locator(".step")).toContainText("1");
  page.off("dialog", acceptBudget);
  await page.getByText("Proceed to checkout").click();
  await page.getByText("Add a Pune address").click();
  await page.getByLabel("Address label").fill("Home");
  await page.getByLabel("Flat or house number").fill("1");
  await page.getByLabel("Street and building").fill("Test Street");
  await page.getByLabel("Locality").fill("Test locality");
  await page.getByLabel("PIN code").fill("411001");
  await page.getByText("Save address").click();
  await page.getByText("Review order").click();
  await page.getByRole("button", { name: /Place order for/ }).click();
  await page.getByText("Track order").click();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Cancel order" }).click();
  await expect(page.getByRole("heading", { name: "Cancelled" })).toBeVisible();
  await page.goto("/orders");
  await page.getByRole("button", { name: "Cancelled", exact: true }).click();
  await page.getByText("Reorder to cart").click();
  await expect(page.getByText("Clear cart")).toBeVisible();
  await page.goto("/");
  const launcher = page.getByRole("button", { name: "Ask Genie" });
  const original = page.url();
  await launcher.click();
  await expect(page).toHaveURL(original);
  await page.getByLabel("Message Genie").fill("Lunch");
  await page.getByLabel("Minimize Genie").click();
  await expect(page.locator(".gn")).toBeHidden();
  await launcher.click();
  await expect(page.getByLabel("Message Genie")).toHaveValue("Lunch");
  for (const width of [1280, 768, 320, 390]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(page.locator(".gn-compose textarea")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    if (width === 1280 || width === 390)
      await page.screenshot({ path: "test-results/genie" + width + ".png" });
  }
  await page.getByText("Picks for now").click();
  await expect(page.locator(".gn-text").last()).toContainText("IST", {
    timeout: 15000,
  });
  await expect(page.locator(".gn-choice").first()).toBeVisible();
  await page.getByLabel("Message Genie").fill("Abhi kya khaun?");
  await page.getByLabel("Message Genie").press("Enter");
  await expect(page.locator(".gn-text").last()).toContainText(
    "Abhi ke suggestions",
    { timeout: 15000 },
  );
  await page.getByLabel("New conversation").click();
  await page.getByText("Check my cart").click();
  await expect(page.locator(".gn-trace")).toBeVisible();
  await page.locator(".gn-trace summary").click();
  await expect(page.locator(".gn-trace")).toContainText("view_cart");
  const message = page.getByLabel("Message Genie");
  await expect(message).toBeEditable();
  await message.fill("ok place the orders");
  await message.press("Enter");
  await expect(page.getByText("Confirm order")).toBeVisible();
  await page.getByText("No, stop").click();
  await expect(page.getByLabel("Stop reply")).toHaveCount(0);
  await page.reload();
  await launcher.click();
  await page.getByLabel("Chat history").click();
  await page.locator(".gn-list span").first().click();
  await expect(page.locator(".gn-user")).toHaveCount(3);
  await expect(page.getByText("Confirm order")).toHaveCount(0);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByLabel("Show live cart").click();
  await expect(page.locator(".gn-line")).toBeVisible();
  await page.getByLabel("Close panel").click();
  await message.fill("order me a food i putted in the cart");
  await message.press("Enter");
  await page.getByText("Confirm order").click();
  await page.getByLabel("Show live cart").click();
  await expect(page.locator(".gn-empty")).toBeVisible();
  await page.getByLabel("Close panel").click();
  await expect(page.locator(".gn-order b")).toHaveText("DELIVERED", {
    timeout: 35000,
  });
  await page.getByRole("link", { name: "View order" }).click();
  await expect(
    page.getByRole("heading", { name: "Delivered", exact: true }),
  ).toBeVisible({ timeout: 35000 });
  await expect(page.locator(".timeline li.done")).toHaveCount(5);
  await expect(page.getByRole("button", { name: "Cancel order" })).toHaveCount(
    0,
  );
});
