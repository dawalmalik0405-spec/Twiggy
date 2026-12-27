export type Restaurant = {
  distance?: number;
  eta?: number;
  id: string;
  name: string;
  city: string;
  cuisine: string;
  is_open: boolean;
  rating: number;
  price_band: number;
};
export type Dish = {
  blockedReason?: string;
  eta?: number;
  id: string;
  name: string;
  restaurant_id: string;
  restaurant_name?: string | null;
  price: number;
  prep_minutes: number;
  allergens: string[];
  veg_type: string;
  jain_friendly: boolean;
  rating: number;
  spice_level: number;
};
export type Catalogue = { restaurants: Restaurant[]; dishes: Dish[] };
export const photos: Record<string, number[]> = {
  Biryani: [1],
  "South Indian": [0, 8],
  "North Indian": [2, 15],
  Chinese: [3, 13, 14],
  "Street Food": [4, 9],
  Desserts: [5, 10],
  Healthy: [6, 12],
  Seafood: [7, 11],
};
export function filterMenu(
  r: Restaurant,
  dishes: Dish[],
  q: string,
  veg: boolean,
  cheap: boolean,
) {
  const query = q.trim().toLowerCase();
  const match = [r.name, r.cuisine].some((s) =>
    s.toLowerCase().includes(query),
  );
  return dishes.filter(
    (d) =>
      d.restaurant_id === r.id &&
      (match || d.name.toLowerCase().includes(query)) &&
      (!veg || d.veg_type === "veg") &&
      (!cheap || d.price <= 300),
  );
}
export const lowest = (menu: Dish[]) => Math.min(...menu.map((d) => d.price));
