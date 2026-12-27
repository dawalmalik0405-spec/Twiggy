import { Link } from "react-router-dom";
import { QuantityControl } from "./QuantityControl";
import { DishPhoto } from "./DishPhoto";
import type { Cart } from "./CartDrawer";
export function CartContents({ cart }: { cart?: Cart }) {
  if (!cart) return <p role="status">Waiting for your cart…</p>;
  if (!cart.items.length || !cart.restaurant) return <p>Your cart is empty.</p>;
  const restaurant = cart.restaurant;
  const multiple = cart.items.some((d) => d.restaurant_id !== restaurant.id);
  return (
    <div className="stack">
      <h3>{restaurant.name}</h3>
      <p>
        {restaurant.city} ·{" "}
        {multiple ? "Multiple restaurants" : restaurant.cuisine}
      </p>
      {cart.items.map((d) => (
        <div className="dish" key={d.id}>
          <div>
            <b>{d.name}</b>
            {multiple && (
              <Link
                className="textlink"
                to={"/?city=" + restaurant.city + "&menu=" + d.restaurant_id}
              >
                {d.restaurant_name ?? d.restaurant_id}
              </Link>
            )}
            <p>
              ₹{d.price} × {cart.quantities[d.id]} · ₹
              {d.price * cart.quantities[d.id]}
            </p>
          </div>
          <DishPhoto name={d.name} />
          <QuantityControl
            dish={d}
            cart={cart}
            open={restaurant.is_open && !d.blockedReason}
          />
          <button
            className="textlink"
            disabled={cart.busy}
            onClick={() => cart.adjust(d, -cart.quantities[d.id])}
          >
            Remove
          </button>
          {d.blockedReason && <p role="alert">{d.blockedReason}</p>}
        </div>
      ))}
      <div className="between">
        <Link
          className="textlink"
          to={
            "/?city=" +
            restaurant.city +
            (multiple ? "" : "&menu=" + restaurant.id)
          }
        >
          Add more items
        </Link>
        <button
          className="pill"
          disabled={cart.busy}
          onClick={() => window.confirm("Clear your cart?") && cart.clear()}
        >
          Clear cart
        </button>
      </div>
      {!restaurant.is_open && <p role="alert">This restaurant is closed.</p>}
      {cart.warnings.map((w) => (
        <p role="alert" key={w}>
          {w}
        </p>
      ))}
      {cart.eta != null && (
        <p>
          Estimated delivery · {cart.eta} min
          {cart.location_source === "city_center" && " (city centre estimate)"}
        </p>
      )}
      {cart.requires_second_confirmation && (
        <p>Orders above ₹2,000 require an extra confirmation at checkout.</p>
      )}
      <div className="between">
        <span>Subtotal</span>₹{cart.subtotal}
      </div>
      <div className="between">
        <b>Total</b>
        <b>₹{cart.total}</b>
      </div>
      <p>
        Budget ₹{cart.budget} ·{" "}
        {cart.remaining >= 0
          ? "₹" + cart.remaining + " left"
          : "₹" + Math.abs(cart.remaining) + " over budget"}
      </p>
    </div>
  );
}
