import { Link } from "react-router-dom";
import type { Browse } from "../hooks/useBrowse";
import { useRestaurants, useCatalogue } from "../hooks/useRestaurants";
import { cityList } from "../api/restaurants";
import { FoodResults, Pages } from "./FoodResults";
import { SearchHero } from "./SearchHero";
import { Categories } from "./Categories";
import { ResultFilters } from "./ResultFilters";
import { RestaurantSummaryCard } from "./RestaurantCard";

export function RestaurantSearch({ browse }: { browse: Browse }) {
  const { params, city, q, cuisine, change } = browse;
  const locations = useCatalogue("/cities", cityList);
  const search = useRestaurants(params, city);
  const { data } = search;
  return (
    <main>
      <SearchHero
        q={q}
        available
        onSearch={(value, replace) => change({ q: value }, replace)}
      />
      <div className="flex flex-wrap items-center gap-3 my-4">
        <label>
          Delivery city{" "}
          <select
            className="pill"
            disabled={!locations.data}
            value={city}
            onChange={(event) =>
              change({ city: event.target.value, cuisine: null })
            }
          >
            {(locations.data?.cities ?? [city]).map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        {locations.isError && (
          <button className="pill" onClick={() => locations.refetch()}>
            Retry loading cities
          </button>
        )}
        <button
          className="pill"
          onClick={() => change({ dishes: "1", rating: null })}
        >
          Browse dishes
        </button>
        {data && (
          <small>
            {data.location_source === "city_center"
              ? "Estimates use the city centre."
              : "Estimates use your default address."}{" "}
            <Link className="textlink" to="/addresses">
              Delivery addresses
            </Link>
          </small>
        )}
      </div>
      {!!data?.cuisines.length && (
        <Categories
          cuisines={data.cuisines}
          cuisine={cuisine}
          onSelect={(value) => change({ cuisine: value })}
        />
      )}
      <section id="results">
        <ResultFilters browse={browse} />
        {search.isError ? (
          <div role="alert" className="py-10">
            <p>
              {search.error.name === "Error"
                ? search.error.message
                : "Could not load restaurants."}
            </p>
            <button className="pill" onClick={() => search.refetch()}>
              Try again
            </button>
            <button className="pill" onClick={() => browse.home()}>
              Reset search
            </button>
          </div>
        ) : !data || search.isPlaceholderData ? (
          <p role="status" className="py-10">
            Finding restaurants…
          </p>
        ) : !data.restaurants.length && !data.dishes?.length ? (
          <div role="status" className="py-10">
            <p>No matches for this search and your saved food preferences.</p>
            <button className="pill" onClick={() => browse.home()}>
              Reset search
            </button>
          </div>
        ) : (
          <>
            {!!data.dishes?.length && (
              <section className="my-6">
                <h2>Matching dishes ({data.dish_total})</h2>
                <FoodResults dishes={data.dishes} />
              </section>
            )}
            {!!data.restaurants.length && (
              <p className="mb-4" role="status">
                {data.total} {data.total === 1 ? "restaurant" : "restaurants"} ·
                Prices and fastest delivery estimates reflect matching dishes.
              </p>
            )}
            <div className="cards">
              {data.restaurants.map((r) => (
                <RestaurantSummaryCard key={r.id} restaurant={r} />
              ))}
            </div>
            <Pages
              page={data.page}
              size={data.page_size}
              total={Math.max(data.total, data.dish_total ?? 0)}
              browse={browse}
            />
          </>
        )}
      </section>
    </main>
  );
}
