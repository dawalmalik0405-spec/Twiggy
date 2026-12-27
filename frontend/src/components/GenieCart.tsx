import { useContext } from "react";
import { Link } from "react-router-dom";
import { ShoppingBag, Minus, Plus, Clock3, ArrowRight } from "lucide-react";
import { CartContext } from "../hooks/useCart";

export function GenieCart({
  preview,
  busy,
}: {
  preview: () => void;
  busy: boolean;
}) {
  const cart = useContext(CartContext);
  return (
    <aside className="gn-cart" aria-label="Genie cart">
      <h2>
        <ShoppingBag size={19} /> Your cart
      </h2>
      {!cart ? (
        <p role="status">Loading cart…</p>
      ) : (
        <>
          {cart.items.length === 0 ? (
            <div className="gn-empty">
              <ShoppingBag size={34} />
              <b>Your cart is empty</b>
              <p>Ask Genie for ideas, then add a dish here.</p>
            </div>
          ) : (
            <>
              <h3>{cart.restaurant?.name}</h3>
              {cart.items.map((d) => (
                <div className="gn-line" key={d.id}>
                  <b>{d.name}</b>
                  {d.restaurant_name && <p>{d.restaurant_name}</p>}
                  <div>
                    <span>₹{d.price * cart.quantities[d.id]}</span>
                    <div className="gn-counter">
                      <button
                        disabled={busy || cart.busy}
                        aria-label={"Decrease " + d.name}
                        onClick={() => cart.adjust(d, -1)}
                      >
                        <Minus size={14} />
                      </button>
                      {cart.quantities[d.id]}
                      <button
                        disabled={busy || cart.busy || !!d.blockedReason}
                        aria-label={"Increase " + d.name}
                        onClick={() => cart.adjust(d, 1)}
                      >
                        <Plus size={14} />
                      </button>
                    </div>
                  </div>
                  {d.blockedReason && <p>{d.blockedReason}</p>}
                </div>
              ))}
              {cart.eta != null && (
                <p className="gn-eta">
                  <Clock3 size={15} />
                  {cart.eta} min delivery
                </p>
              )}
              <div className="gn-total">
                Total <b>₹{cart.total}</b>
              </div>
              <button
                className="gn-primary"
                disabled={busy || cart.busy || !cart.restaurant?.is_open}
                onClick={preview}
              >
                Preview order <ArrowRight size={16} />
              </button>
              <Link className="gn-review" to="/cart">
                Open full cart
              </Link>
            </>
          )}
          <div className="gn-budget">
            <div>
              Order budget <b>₹{cart.budget}</b>
            </div>
            <progress max={Math.max(1, cart.budget)} value={cart.total} />
            <p>
              ₹{Math.abs(cart.remaining)}{" "}
              {cart.remaining < 0 ? "over budget" : "remaining"}
            </p>
          </div>
        </>
      )}
    </aside>
  );
}
