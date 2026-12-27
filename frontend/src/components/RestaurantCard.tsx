import { Link, useSearchParams } from "react-router-dom";
import { Clock3, Star, Heart } from "lucide-react";
import { photos, lowest, type Restaurant, type Dish } from "../catalogue";
import type { RestaurantSummary } from "../api/restaurants";
import { FavouriteButton } from "./FavouriteButton";

export function RestaurantSummaryCard({
  restaurant: r,
}: {
  restaurant: RestaurantSummary;
}) {
  const [params] = useSearchParams();
  const target = new URLSearchParams(params);
  target.set("menu", r.id);
  target.set("city", r.city);
  for (const key of ["q", "page", "rating", "cuisine", "band", "open"])
    target.delete(key);
  const images = photos[r.cuisine] ?? [0];
  const image = images[Number(r.id.slice(1)) % images.length];
  return (
    <article className="card">
      <Link to={"?" + target} onClick={() => window.scrollTo(0, 0)}>
        <img loading="lazy" alt="" src={"/" + image + ".webp"} />
        <div className="title">
          <h3>{r.name}</h3>
          <strong>
            <Star size={12} fill="white" />
            {r.rating.toFixed(1)}
          </strong>
        </div>
        <p>
          {r.cuisine} · {"₹".repeat(r.price_band)}
        </p>
        <small className="flex-wrap">
          <Clock3 size={15} />
          {r.is_open ? "Open · Est. from " + r.eta_minutes + " min" : "Closed"}
          {" · "}
          {r.distance_km.toFixed(1)} km
        </small>
        <p>
          {r.cheapest_dish} · ₹{r.min_price}
        </p>
      </Link>
      <FavouriteButton id={r.id} name={r.name} overlay />
    </article>
  );
}
type Props = {
  restaurant: Restaurant;
  menu: Dish[];
  params: URLSearchParams;
  liked: boolean;
  onSave?: () => void;
};
export function RestaurantCard({
  restaurant: r,
  menu,
  params,
  liked,
  onSave,
}: Props) {
  const images = photos[r.cuisine] ?? [0];
  const i = Number(r.id.slice(1));
  return (
    <article key={r.id} className="card">
      <Link
        to={
          "?" +
          new URLSearchParams({
            ...Object.fromEntries(params),
            menu: r.id,
          })
        }
        onClick={() => window.scrollTo(0, 0)}
      >
        <img
          loading="lazy"
          alt=""
          src={"/" + images[i % images.length] + ".webp"}
        />
        <div className="title">
          <h3>{r.name}</h3>
          <strong>
            <Star size={12} fill="white" />
            {r.rating.toFixed(1)}
          </strong>
        </div>
        <p>
          {r.cuisine} · From ₹{lowest(menu)}
        </p>
        <small>
          <Clock3 size={15} />
          {r.is_open
            ? "Open · Prep from " +
              Math.min(...menu.map((d) => d.prep_minutes)) +
              " min"
            : "Closed"}{" "}
          · {"₹".repeat(r.price_band)}
          {r.distance != null && " · " + r.distance.toFixed(1) + " km"}
          {r.eta != null && " · Est. " + r.eta + " min"}
        </small>
        {params.get("q") && <p>{menu[0].name}</p>}
      </Link>
      <button
        className="heart"
        aria-label={"Save " + r.name}
        aria-pressed={liked}
        onClick={onSave}
        disabled={!onSave}
      >
        <Heart fill={liked ? "currentColor" : "none"} />
      </button>
    </article>
  );
}
