import { Link } from "react-router-dom";
import { FavouriteButton } from "../components/FavouriteButton";
import { photos } from "../catalogue";
import { CatalogueStatus, FoodResults } from "../components/FoodResults";
import { useFavourites } from "../hooks/useFavourites";

export function FavouritesPage() {
  const query = useFavourites();
  const saved = query.data;
  return (
    <main>
      <h1>Your favourites</h1>
      {!saved || query.isError ? (
        <CatalogueStatus query={query} />
      ) : (
        <div className="stack my-6">
          {saved.unavailable_ids.length > 0 && (
            <section>
              <h2>Unavailable items</h2>
              {saved.unavailable_ids.map((id) => (
                <p key={id}>
                  {id} <FavouriteButton id={id} name={id} />
                </p>
              ))}
            </section>
          )}
          {!saved.restaurants.length &&
            !saved.dishes.length &&
            !saved.unavailable_ids.length && (
              <div className="panel stack">
                <p>Tap the heart on a restaurant or dish to save it here.</p>
                <Link className="textlink" to="/">
                  Explore restaurants →
                </Link>
              </div>
            )}
          {saved.restaurants.length > 0 && (
            <section>
              <h2>Saved restaurants</h2>
              <div className="cards my-4">
                {saved.restaurants.map((r) => (
                  <article className="card" key={r.id}>
                    <Link
                      to={
                        "/?" + new URLSearchParams({ city: r.city, menu: r.id })
                      }
                    >
                      <img
                        src={"/" + (photos[r.cuisine]?.[0] ?? 0) + ".webp"}
                        loading="lazy"
                        alt=""
                      />
                      <h3>{r.name}</h3>
                      <p>
                        {r.cuisine} · {r.city} · {r.rating} ★
                      </p>
                      <small>
                        {r.is_open ? "Open" : "Closed"} ·{" "}
                        {r.distance_km.toFixed(1)} km
                      </small>
                    </Link>
                    <FavouriteButton id={r.id} name={r.name} overlay />
                  </article>
                ))}
              </div>
            </section>
          )}
          {saved.dishes.length > 0 && (
            <section>
              <h2>Saved dishes</h2>
              <FoodResults dishes={saved.dishes} />
            </section>
          )}
        </div>
      )}
    </main>
  );
}
