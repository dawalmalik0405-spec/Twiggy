import type { Dish } from "./catalogue";
export function matchesDish(d: Dish, params: URLSearchParams) {
  const diet = params.get("diet");
  if (
    diet === "jain"
      ? d.veg_type !== "veg" || !d.jain_friendly
      : diet && d.veg_type !== diet
  )
    return false;
  if (params.has("price") && d.price > Number(params.get("price")))
    return false;
  if (params.has("rating") && d.rating < Number(params.get("rating")))
    return false;
  if (params.has("eta") && (d.eta == null || d.eta > Number(params.get("eta"))))
    return false;
  if (params.has("spice") && d.spice_level !== Number(params.get("spice")))
    return false;
  const exclude = params.get("exclude")?.split(",") ?? [];
  return !exclude.some((a) => d.allergens.includes(a));
}
