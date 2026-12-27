import { it, expect } from "vitest";
import { restaurantParams } from "./api/restaurants";
import { address } from "./account";

it("keeps allergen exclusions and the stricter price limit", () => {
  const params = new URLSearchParams(
    "veg=1&cheap=1&price=200&exclude=peanut,egg&spice=0",
  );
  const query = new URLSearchParams(restaurantParams(params, "Pune"));
  expect(query.get("city")).toBe("Pune");
  expect(query.get("veg")).toBe("true");
  expect(query.get("max_price")).toBe("200");
  expect(query.get("spice_level")).toBe("0");
  expect(query.getAll("exclude_allergens")).toEqual(["peanut", "egg"]);
});

it("rejects an invalid PIN and incomplete coordinates together", () => {
  const result = address.safeParse({
    label: "Home",
    house: "1",
    line: "Road",
    locality: "Area",
    city: "Pune",
    postal: "",
    lat: "91",
    lng: "",
    isDefault: false,
  });
  expect(result.error?.issues.map((issue) => issue.path[0])).toEqual([
    "postal",
    "lat",
    "lng",
  ]);
});
