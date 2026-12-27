import { Link } from "react-router-dom";
import { Page, Row, Unavailable } from "../components/Page";
import { CartContents } from "../components/CartContents";
import type { Cart } from "../components/CartDrawer";
export function CartPage({
  cart,
  approve,
}: {
  cart?: Cart;
  approve?: () => void;
}) {
  const ready =
    cart?.items.length &&
    cart.restaurant?.is_open &&
    !cart.busy &&
    !cart.items.some((d) => d.blockedReason) &&
    cart.remaining >= 0 &&
    !cart.warnings.length;
  return (
    <Page title="Your cart">
      <div className="split">
        <section className="panel stack">
          <CartContents cart={cart} />
          <Link className="textlink" to="/">
            Explore restaurants →
          </Link>
        </section>
        <aside className="panel stack">
          <h2>Before checkout</h2>
          <Row to="/addresses">Delivery address</Row>
          <Row to="/preferences">Diet, allergens and budget</Row>
          {cart && cart.remaining < 0 && (
            <button
              disabled={
                !approve ||
                cart.busy ||
                !cart.restaurant?.is_open ||
                cart.items.some((item) => item.blockedReason)
              }
              className="action secondary"
              onClick={approve}
            >
              Approve ₹{cart.total} for this order only
            </button>
          )}
          {ready ? (
            <Link className="action" to="/checkout">
              Proceed to checkout
            </Link>
          ) : (
            <>
              <Unavailable>
                Checkout requires a verified cart and delivery address.
              </Unavailable>
              <button className="action" disabled>
                Proceed to checkout
              </button>
            </>
          )}
        </aside>
      </div>
    </Page>
  );
}
