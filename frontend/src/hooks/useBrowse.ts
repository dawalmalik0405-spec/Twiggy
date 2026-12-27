import { useSearchParams } from "react-router-dom";
import { cities } from "../account";
import { useSession } from "./Session";
import { matchesDish } from "../search";
import { filterMenu, lowest, type Catalogue } from "../catalogue";

export function useBrowse(catalogue?: Catalogue, saved?: string[]) {
  const restaurants = catalogue?.restaurants ?? [];
  const dishes = catalogue?.dishes ?? [];
  const [params, set] = useSearchParams();
  const { session } = useSession();
  const city =
    cities.find((c) => c === params.get("city")) ??
    session?.user.city ??
    cities[0];
  const q = params.get("q") || "";
  const selected = restaurants.find(
    (r) => r.id === params.get("menu") && r.city === city,
  );
  const cuisine = params.get("cuisine");
  const veg = params.has("veg"),
    cheap = params.has("cheap"),
    open = params.has("open"),
    favs = params.has("saved");
  const sort = params.get("sort") || "Recommended";
  function change(values: Record<string, string | null>, replace = false) {
    const next = new URLSearchParams(params);
    if (!("page" in values)) next.delete("page");
    for (const [key, value] of Object.entries(values))
      if (value) next.set(key, value);
      else next.delete(key);
    set(next, { replace });
  }
  const local = restaurants.filter((r) => r.city === city);
  const results = local
    .filter(
      (r) =>
        (!selected || selected === r) &&
        (selected ||
          !params.has("band") ||
          r.price_band === Number(params.get("band"))) &&
        (selected || !cuisine || r.cuisine === cuisine) &&
        (selected || !open || r.is_open) &&
        (selected || !favs || saved?.includes(r.id)),
    )
    .map((r) => ({
      r,
      menu: filterMenu(r, dishes, q, veg, cheap).filter((d) =>
        matchesDish(d, params),
      ),
    }))
    .filter((x) => x.menu.length);

  results.sort((a, b) =>
    sort === "Distance"
      ? (a.r.distance ?? Infinity) - (b.r.distance ?? Infinity)
      : sort === "Delivery time"
        ? Math.min(...a.menu.map((d) => d.eta ?? Infinity)) -
          Math.min(...b.menu.map((d) => d.eta ?? Infinity))
        : sort === "Highest price"
          ? Math.max(...b.menu.map((d) => d.price)) -
            Math.max(...a.menu.map((d) => d.price))
          : sort === "Rating"
            ? b.r.rating - a.r.rating
            : sort === "Price"
              ? lowest(a.menu) - lowest(b.menu)
              : Number(b.r.is_open) - Number(a.r.is_open) ||
                b.r.rating - a.r.rating,
  );
  function home(next = city) {
    set(next ? { city: next } : {});
    window.scrollTo(0, 0);
  }
  function showSaved() {
    set(city ? { city, saved: "1" } : { saved: "1" });
  }
  return {
    dishes,
    cities,
    city,
    home,
    showSaved,
    params,
    change,
    local,
    cuisine,
    selected,
    results,
    q,
    favs,
    veg,
    cheap,
    open,
    sort,
  };
}
export type Browse = ReturnType<typeof useBrowse>;
