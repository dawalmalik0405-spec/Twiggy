import { useRef, useEffect } from "react";
import { X } from "lucide-react";
import { Link } from "react-router-dom";
import { CartContents } from "./CartContents";
import type { CartActions } from "./QuantityControl";
import type { Dish, Restaurant } from "../catalogue";
export type Cart = CartActions & {
  version: number;
  items: Dish[];
  restaurant: Restaurant | null;
  total: number;
  subtotal: number;
  budget: number;
  remaining: number;
  eta: number | null;
  location_source: string | null;
  requires_second_confirmation: boolean;
  warnings: string[];
  clear: () => void;
};
export function CartDrawer({
  cart,
  onClose,
}: {
  cart?: Cart;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog ref={dialog} onCancel={onClose} aria-label="Cart">
      <div className="heading">
        <h2>Your cart</h2>
        <button aria-label="Close cart" onClick={onClose}>
          <X />
        </button>
      </div>
      <CartContents cart={cart} />
      <Link to="/cart" className="action mt-6" onClick={onClose}>
        View full cart
      </Link>
    </dialog>
  );
}
