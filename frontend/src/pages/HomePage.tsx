import { Link } from "react-router-dom";
import { ArrowLeft, Store, Heart } from "lucide-react";
import type { Catalogue } from "../catalogue";
import { useBrowse } from "../hooks/useBrowse";

import type { Cart } from "../components/CartDrawer";
import { Categories } from "../components/Categories";
import { DishList } from "../components/DishList";
import { RestaurantCard } from "../components/RestaurantCard";
import { RestaurantSearch } from "../components/RestaurantSearch";
import { FavouritesPage } from "./FavouritesPage";
import { MenuPage, DishesPage, DishDetailsPage } from "./FoodPages";
import { ResultFilters } from "../components/ResultFilters";
import { SearchHero } from "../components/SearchHero";

type Props = {
  catalogue?: Catalogue;
  cart?: Cart;
  favourites?: { ids: string[]; toggle: (id: string) => void };
};
export function HomePage({ catalogue, cart, favourites }: Props) {
  const browse = useBrowse(catalogue, favourites?.ids);
  const { favs, selected, change, q, local, cuisine, results, params } = browse;
  const available = !!catalogue && (!favs || !!favourites);
  const Icon = favs ? Heart : Store;
  const dish = params.get("dish");
  const menu = params.get("menu");
  if (dish) return <DishDetailsPage dishId={dish} browse={browse} />;
  if (favs && !menu && !catalogue) return <FavouritesPage />;
  if (menu && !catalogue)
    return <MenuPage restaurantId={menu} browse={browse} />;
  if (params.has("dishes") && !favs) return <DishesPage browse={browse} />;
  if (!catalogue && !favs) return <RestaurantSearch browse={browse} />;
  return (
    <>
      <main>
        {selected && (
          <button className="mb-4" onClick={() => change({ menu: null })}>
            <ArrowLeft />
            Restaurants
          </button>
        )}
        <SearchHero
          selected={selected}
          q={q}
          available={available}
          onSearch={(value, replace) => change({ q: value }, replace)}
        />
        {!selected && !favs && local.length > 0 && (
          <Categories
            cuisines={local.map((r) => r.cuisine)}
            cuisine={cuisine}
            onSelect={(value) => change({ cuisine: value })}
          />
        )}
        <section id="results">
          {!available ? (
            <div
              role="status"
              className="flex flex-col items-center gap-3 py-10 text-center"
            >
              <Icon size={36} className="text-orange-700" />
              <h2>
                {favs ? "Favourites unavailable" : "Restaurants unavailable"}
              </h2>
              <p>
                {favs
                  ? "Saved restaurants will appear once favourites are connected."
                  : "The restaurant catalogue isn’t connected yet. Search and ordering are unavailable."}
              </p>
              <Link className="action secondary" to="/preferences">
                Set food preferences
              </Link>
            </div>
          ) : (
            <>
              <ResultFilters browse={browse} />
              {(selected || favs || q) && (
                <DishList browse={browse} cart={cart} favourites={favourites} />
              )}
              {!results.length &&
                !(favs && favourites?.ids.some((id) => id.startsWith("D"))) && (
                  <p className="py-10">
                    {favs && !favourites?.ids.length
                      ? "Tap a heart on a restaurant to save it here."
                      : "No matches here. Try another search or clear your filters."}
                  </p>
                )}
              {!selected && (
                <div className="cards">
                  {results.map(({ r, menu }) => (
                    <RestaurantCard
                      key={r.id}
                      restaurant={r}
                      menu={menu}
                      params={params}
                      liked={!!favourites?.ids.includes(r.id)}
                      onSave={
                        favourites ? () => favourites.toggle(r.id) : undefined
                      }
                    />
                  ))}
                </div>
              )}
              {selected && cart && cart.items.length > 0 && (
                <Link className="action menu-footer" to="/cart">
                  View cart · ₹{cart.total}
                </Link>
              )}
            </>
          )}
        </section>
      </main>
    </>
  );
}
