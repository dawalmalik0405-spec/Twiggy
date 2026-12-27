import type { Dish } from "../catalogue";
import { useContext } from "react";
import { CartContext } from "../hooks/useCart";
export type CartActions = {
  busy?: boolean;
  quantities: Record<string, number>;
  adjust: (dish: Dish, delta: number) => void;
};
export function QuantityControl({
  dish: d,
  cart: supplied,
  open,
}: {
  dish: Dish;
  cart?: CartActions;
  open: boolean;
}) {
  const active = useContext(CartContext);
  const cart = supplied ?? active;
  const quantity = cart?.quantities[d.id];
  return quantity ? (
    <div className="step">
      <button
        aria-label={"Remove one " + d.name}
        disabled={cart?.busy}
        onClick={() => cart?.adjust(d, -1)}
      >
        −
      </button>
      {quantity}
      <button
        disabled={!open || quantity >= 20 || cart?.busy}
        aria-label={"Add one " + d.name}
        onClick={() => cart?.adjust(d, 1)}
      >
        +
      </button>
    </div>
  ) : (
    <button
      className="pill"
      disabled={!open || !cart || cart.busy}
      onClick={() => cart?.adjust(d, 1)}
    >
      Add +
    </button>
  );
}
