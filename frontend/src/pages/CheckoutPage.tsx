import { useState, useEffect, useContext } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { useSession } from "../hooks/Session";
import { CartContext } from "../hooks/useCart";
import { useAddresses } from "../hooks/useAddresses";
import { previewOrder, placeOrder } from "../api/orders";
import { Page, Unavailable } from "../components/Page";
import { OrderSummary } from "../components/OrderSummary";
import { OrderAction } from "../components/OrderAction";
import { time, type Preview, type Summary, type Action } from "../orders";

function Confirmation({
  preview,
  confirm,
}: {
  preview: Preview;
  confirm?: Action;
}) {
  const [now, tick] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const seconds = Math.ceil((Date.parse(preview.expiresAt) - now) / 1000);
  if (!(seconds > 0))
    return (
      <Unavailable>
        Confirmation expired. Return to your cart for a new review.
      </Unavailable>
    );
  const second = preview.stage === "second";
  return (
    <>
      <h2>{second ? "Confirm once more" : "Review your order"}</h2>
      {preview.warnings.map((w) => (
        <p key={w} role="alert">
          {w}
        </p>
      ))}
      {preview.requiresSecond && (
        <p className="notice">
          {second ? "Final approval for" : "Two approvals required for"} ₹
          {preview.total}.
        </p>
      )}
      <p>
        Expires {time(preview.expiresAt)} IST · {seconds}s left
      </p>
      <OrderAction
        id={preview.confirmationId}
        action={confirm}
        label={
          second || !preview.requiresSecond
            ? "Place order for ₹" + preview.total
            : "Continue to second approval"
        }
      />
    </>
  );
}
export function CheckoutPage() {
  const { session } = useSession();
  const cart = useContext(CartContext);
  const book = useAddresses();
  const cache = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const [choice, select] = useState<string | undefined>(
    location.state?.addressId,
  );
  const [preview, setPreview] = useState<Preview>();
  const addresses =
    book.data?.addresses
      .filter((a) => a.city === cart?.restaurant?.city)
      .map((a) => ({
        id: a.id,
        text: [a.house, a.line, a.locality, a.city, a.postal].join(", "),
      })) ?? [];
  const selected =
    addresses.find((a) => a.id === choice)?.id ??
    addresses.find((a) => a.id === book.data?.default_address_id)?.id ??
    addresses[0]?.id;
  const summary: Summary | undefined =
    cart?.restaurant && cart.eta != null
      ? {
          restaurant: cart.restaurant.name,
          address:
            addresses.find((a) => a.id === selected)?.text ??
            "Select an address",
          total: cart.total,
          subtotal: cart.subtotal,
          eta: cart.eta,
          items: cart.items.map((d) => ({
            ...d,
            diet: d.veg_type,
            quantity: cart.quantities[d.id],
          })),
        }
      : undefined;
  async function review(id: string) {
    if (!session || !cart) return;
    setPreview(await previewOrder(session, id, cart.version));
  }
  async function confirm(id: string) {
    if (!session) return;
    const result = await placeOrder(session, id);
    if ("confirmationId" in result) {
      setPreview(result);
      return;
    }
    cache.setQueryData(["order", session.user.id, result.id], result);
    await Promise.all(
      ["cart", "orders"].map((key) =>
        cache.invalidateQueries({ queryKey: [key, session.user.id] }),
      ),
    );
    navigate("/orders/" + result.id + "/success", { replace: true });
  }
  const details = preview ?? summary;
  return (
    <Page title="Checkout" back="/cart" label="Your cart">
      <div className="split">
        {details ? (
          <OrderSummary details={details} />
        ) : (
          <section className="panel stack">
            <h2>Order summary</h2>
            <Unavailable>
              You need a nonempty cart from an open restaurant to review an
              order.
            </Unavailable>
            <Link className="textlink" to="/cart">
              Return to cart
            </Link>
          </section>
        )}
        <aside className="panel stack">
          {!preview && (
            <>
              <h2>Delivery address</h2>
              {book.isPending && <p role="status">Loading addresses…</p>}
              {book.isError && (
                <button onClick={() => book.refetch()}>
                  Retry loading addresses
                </button>
              )}
              {book.data && !addresses.length && cart?.restaurant && (
                <p role="status">
                  Your items are still in the cart. Save a delivery address in{" "}
                  {cart.restaurant.city} before reviewing your order.
                </p>
              )}
              {summary && (
                <p>
                  The review recalculates delivery time for your selected
                  address.
                </p>
              )}
              {addresses?.map((a) => (
                <label className="check" key={a.id}>
                  <input
                    type="radio"
                    name="address"
                    checked={selected === a.id}
                    onChange={() => select(a.id)}
                  />
                  {a.text}
                </label>
              ))}
              <Link
                className={addresses.length ? "textlink" : "action"}
                to="/addresses"
                state={{ checkoutCity: cart?.restaurant?.city }}
              >
                {!addresses.length && cart?.restaurant
                  ? "Add a " + cart.restaurant.city + " address"
                  : "Add or edit address →"}
              </Link>
            </>
          )}
          <h3>Cash on delivery</h3>
          <p>Simulation only. No payment will be collected.</p>
          {preview ? (
            <>
              <Confirmation
                key={preview.confirmationId}
                preview={preview}
                confirm={confirm}
              />
              <button className="pill" onClick={() => setPreview(undefined)}>
                Start a fresh review
              </button>
            </>
          ) : selected ? (
            <OrderAction
              label="Review order"
              action={
                summary &&
                cart &&
                !cart.busy &&
                cart.remaining >= 0 &&
                !cart.items.some((d) => d.blockedReason)
                  ? review
                  : undefined
              }
              id={selected ?? ""}
            />
          ) : null}
        </aside>
      </div>
    </Page>
  );
}
