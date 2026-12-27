import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { FavouriteButton } from "../components/FavouriteButton";
import {
  dishDetails,
  dishPage,
  restaurantDetails,
  restaurantParams,
} from "../api/restaurants";
import { useCatalogue, useMenu } from "../hooks/useRestaurants";
import type { Browse } from "../hooks/useBrowse";
import { photos } from "../catalogue";
import { SearchHero } from "../components/SearchHero";
import { ResultFilters } from "../components/ResultFilters";
import { DishCard } from "../components/DishCard";
import { CatalogueStatus, FoodResults, Pages } from "../components/FoodResults";

type Props = { browse: Browse };

function FoodList({
  browse,
  data,
}: Props & { data: import("zod").infer<typeof dishPage> }) {
  return (
    <>
      <p className="my-4" role="status">
        {data.total
          ? data.total + (data.total === 1 ? " dish" : " dishes")
          : "No dishes match these filters."}
        {" · "}Estimates use{" "}
        {data.location_source === "city_center"
          ? "the city centre"
          : "your default address"}
        .
      </p>
      <FoodResults dishes={data.dishes} />
      <Pages
        page={data.page}
        size={data.page_size}
        total={data.total}
        browse={browse}
      />
    </>
  );
}

export function MenuPage({
  restaurantId,
  browse,
}: Props & { restaurantId: string }) {
  const { params, city, q, change } = browse;
  const query = new URLSearchParams(restaurantParams(params, city));
  if (!params.has("city")) query.delete("city");
  const menu = useMenu(restaurantId, query.toString());
  const info = menu.data?.restaurant;
  const images = photos[info?.cuisine ?? ""] ?? [0];
  return (
    <main>
      <Link className="flex gap-2 mb-4" to={"/?city=" + (info?.city ?? city)}>
        <ArrowLeft /> Restaurants
      </Link>
      {info && (
        <>
          <img
            className="w-full h-48 object-cover rounded-2xl"
            src={
              "/" + images[Number(info.id.slice(1)) % images.length] + ".webp"
            }
            alt=""
          />
          <SearchHero
            selected={info}
            q={q}
            available
            onSearch={(value, replace) => change({ q: value }, replace)}
          />
          <p className="my-4">
            {info.city} · {info.open_hours} · {"₹".repeat(info.price_band)} ·{" "}
            {info.distance_km.toFixed(1)} km
            {info.eta_minutes != null &&
              " · Est. from " + info.eta_minutes + " min"}
            <FavouriteButton id={info.id} name={info.name} />
          </p>
          {!info.is_open && (
            <p role="status">
              This restaurant is closed. You can still browse the menu.
            </p>
          )}
        </>
      )}
      <section id="results">
        {info && <ResultFilters browse={{ ...browse, selected: info }} />}
        {!menu.data || menu.isPlaceholderData ? (
          <CatalogueStatus query={menu} />
        ) : (
          <FoodList browse={browse} data={menu.data} />
        )}
      </section>
    </main>
  );
}

export function DishesPage({ browse }: Props) {
  const { params, city, q, change } = browse;
  const dishes = useCatalogue(
    "/dishes?" + restaurantParams(params, city),
    dishPage,
  );
  return (
    <main>
      <button
        className="mb-4"
        onClick={() => change({ dishes: null, rating: null })}
      >
        <ArrowLeft /> Restaurants
      </button>
      <SearchHero
        q={q}
        available
        onSearch={(value, replace) => change({ q: value }, replace)}
      />
      <section id="results">
        <ResultFilters browse={browse} />
        {!dishes.data ? (
          <CatalogueStatus query={dishes} />
        ) : (
          <FoodList browse={browse} data={dishes.data} />
        )}
      </section>
    </main>
  );
}

function RestaurantHours({ id }: { id: string }) {
  const result = useCatalogue(
    "/restaurants/" + encodeURIComponent(id),
    restaurantDetails,
  );
  if (!result.data) return <CatalogueStatus query={result} />;
  const r = result.data;
  return (
    <p className="my-4">
      {r.cuisine} · {r.city} · {r.open_hours} · {r.distance_km.toFixed(1)} km
      from{" "}
      {r.location_source === "city_center"
        ? "the city centre"
        : "your default address"}
    </p>
  );
}

export function DishDetailsPage({
  dishId,
  browse,
}: Props & { dishId: string }) {
  const result = useCatalogue(
    "/dishes/" + encodeURIComponent(dishId),
    dishDetails,
  );
  const dish = result.data;
  const back = new URLSearchParams(browse.params);
  back.delete("dish");
  return (
    <main>
      <Link className="flex gap-2 mb-4" to={"/?" + back}>
        <ArrowLeft /> Back to results
      </Link>
      <h2>Dish details</h2>
      {dish ? (
        <>
          <RestaurantHours id={dish.restaurant_id} />
          <DishCard
            dish={dish}
            restaurant={dish.restaurant}
            open={dish.restaurant.is_open}
            detail
          />
        </>
      ) : (
        <CatalogueStatus query={result} />
      )}
    </main>
  );
}
