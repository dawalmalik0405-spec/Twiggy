import { z } from "zod";
import { API_BASE_URL } from "../config";
import type { Session } from "./auth";

import { cities } from "../account";

export const cityList = z.object({ cities: z.array(z.enum(cities)) });
export const restaurantInfo = z.object({
  id: z.string(),
  name: z.string(),
  city: z.string(),
  cuisine: z.string(),
  rating: z.number(),
  is_open: z.boolean(),
  price_band: z.number().int().min(1).max(4),
  distance_km: z.number(),
});
export const restaurantDetails = restaurantInfo.extend({
  open_hours: z.string(),
  location_source: z.enum(["default_address", "city_center"]),
  eta_minutes: z.number().nullable(),
});
export const dishDetails = z
  .object({
    id: z.string(),
    name: z.string(),
    restaurant_id: z.string(),
    restaurant: restaurantInfo,
    price: z.number(),
    rating: z.number(),
    prep_minutes: z.number(),
    veg_type: z.enum(["veg", "egg", "nonveg"]),
    jain_friendly: z.boolean(),
    spice_level: z.number(),
    allergens: z.array(z.string()),
    eta_minutes: z.number(),
    blocked_reason: z.string().nullable(),
  })
  .transform((d) => ({
    ...d,
    eta: d.eta_minutes,
    blockedReason: d.blocked_reason ?? undefined,
  }));
export type DishSummary = z.infer<typeof dishDetails>;
const restaurant = restaurantInfo.extend({
  eta_minutes: z.number(),
  min_price: z.number(),
  matching_dishes: z.number(),
  cheapest_dish: z.string(),
});
export type RestaurantSummary = z.infer<typeof restaurant>;
const pagination = z.object({
  city: z.string(),
  location_source: z.enum(["default_address", "city_center"]),
  page: z.number(),
  page_size: z.number(),
  total: z.number(),
});

export const dishPage = pagination.extend({ dishes: z.array(dishDetails) });
export const menuPage = dishPage.extend({ restaurant: restaurantDetails });
const page = pagination.extend({
  cuisines: z.array(z.string()),
  restaurants: z.array(restaurant),
  dishes: z.array(dishDetails).optional(),
  dish_total: z.number().optional(),
});

const sorts = new Map([
  ["Recommended", "recommended"],
  ["Rating", "rating"],
  ["Price", "price_asc"],
  ["Highest price", "price_desc"],
  ["Delivery time", "eta"],
  ["Distance", "distance"],
]);

export function restaurantParams(params: URLSearchParams, city: string) {
  const query = new URLSearchParams({
    city,
    sort: sorts.get(params.get("sort") ?? "") ?? "recommended",
  });
  for (const [key, name] of Object.entries({
    q: "q",
    cuisine: "cuisine",
    diet: "diet",
    price: "max_price",
    rating: "min_rating",
    eta: "max_eta",
    spice: "spice_level",
    band: "price_band",
    page: "page",
  })) {
    const value = params.get(key);
    if (value) query.set(name, value);
  }
  if (params.has("veg")) query.set("veg", "true");
  if (params.has("open")) query.set("open_only", "true");
  if (params.has("cheap"))
    query.set(
      "max_price",
      String(Math.min(300, Number(query.get("max_price") ?? 300))),
    );
  for (const allergen of params.get("exclude")?.split(",") ?? []) {
    if (allergen) query.append("exclude_allergens", allergen);
  }
  return query.toString();
}

export async function getCatalogue<T>(
  session: Session,
  path: string,
  signal: AbortSignal,
  schema: z.ZodType<T>,
) {
  const response = await fetch(API_BASE_URL + path, {
    headers: { Authorization: "Bearer " + session.access_token },
    signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
  });
  if (response.status === 401) throw new Error("Please sign in again.");
  if (response.status === 404)
    throw new Error("This restaurant or dish was not found.");
  if (response.status === 422)
    throw new Error("Check the search text and filter values.");
  if (!response.ok) throw new Error("Could not load the catalogue.");
  return schema.parse(await response.json());
}

export function getRestaurants(
  session: Session,
  query: string,
  signal: AbortSignal,
) {
  const path = new URLSearchParams(query).has("q")
    ? "/search?"
    : "/restaurants?";
  return getCatalogue(session, path + query, signal, page);
}
