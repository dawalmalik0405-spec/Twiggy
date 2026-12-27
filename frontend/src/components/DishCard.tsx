import type { Dish, Restaurant } from "../catalogue";
import { Link, useSearchParams } from "react-router-dom";
import { Heart } from "lucide-react";
import { DishPhoto } from "./DishPhoto";
import { FavouriteButton } from "./FavouriteButton";
import { QuantityControl, type CartActions } from "./QuantityControl";
export function DishCard({
  dish: d,
  cart,
  open,
  liked,
  onSave,
  restaurant,
  detail = false,
}: {
  dish: Dish;
  cart?: CartActions;
  open: boolean;
  liked?: boolean;
  onSave?: () => void;
  restaurant: Restaurant;
  detail?: boolean;
}) {
  const [params] = useSearchParams();
  const target = new URLSearchParams(params);
  target.set("dish", d.id);
  return (
    <article className="dish" key={d.id}>
      <div>
        <b>
          {detail ? (
            d.name
          ) : (
            <Link className="textlink" to={"?" + target}>
              {d.name}
            </Link>
          )}
        </b>
        <p>
          <Link
            className="textlink"
            to={"/?city=" + restaurant.city + "&menu=" + restaurant.id}
          >
            {restaurant.name}
          </Link>
        </p>
        {open && d.eta != null && <p>Est. delivery {d.eta} min</p>}
        <p>
          ₹{d.price} · {d.rating} ★ · {d.prep_minutes} min prep
        </p>
        <small>
          {d.veg_type} {d.jain_friendly ? "· Jain friendly" : ""} · Spice{" "}
          {d.spice_level}/5
          <br />
          Allergens listed: {d.allergens.join(", ") || "None"}
        </small>
      </div>
      <DishPhoto name={d.name} />
      {onSave ? (
        <button
          aria-label={"Save " + d.name}
          aria-pressed={liked}
          onClick={onSave}
        >
          <Heart fill={liked ? "currentColor" : "none"} />
        </button>
      ) : (
        <FavouriteButton id={d.id} name={d.name} />
      )}
      {d.blockedReason && <p role="alert">{d.blockedReason}</p>}
      <QuantityControl dish={d} cart={cart} open={open && !d.blockedReason} />
    </article>
  );
}
