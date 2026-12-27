import { useState } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { CircleCheck } from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSession } from "../hooks/Session";
import {
  cancelOrder,
  getOrder,
  getOrders,
  reorder as reorderCart,
} from "../api/orders";
import { Page, Unavailable } from "../components/Page";
import { OrderAction } from "../components/OrderAction";
import { Tracking } from "../components/Tracking";
import { OrderSummary } from "../components/OrderSummary";
import { labels, time } from "../orders";

function useReorder() {
  const { session } = useSession();
  const cache = useQueryClient();
  const navigate = useNavigate();
  return async (id: string) => {
    if (!session || !(await reorderCart(session, id))) return;
    await cache.invalidateQueries({ queryKey: ["cart", session.user.id] });
    navigate("/cart");
  };
}

export function OrdersPage() {
  const { session } = useSession();
  const reorder = useReorder();
  const [page, setPage] = useState(1);
  const [tab, choose] = useState("All");
  const query = useQuery({
    queryKey: ["orders", session?.user.id, page, tab],
    queryFn: ({ signal }) => getOrders(session!, page, tab, signal),
    enabled: !!session,
    gcTime: 0,
    retry: false,
    refetchInterval: (q) =>
      q.state.data?.orders.some(
        (o) => !["CANCELLED", "DELIVERED"].includes(o.status),
      )
        ? 5000
        : false,
  });
  const filtered = query.data?.orders;
  return (
    <Page title="Your orders">
      <div className="stack">
        <div className="actions">
          {["All", "Active", "Delivered", "Cancelled"].map((t) => (
            <button
              key={t}
              className="pill"
              aria-pressed={t === tab}
              onClick={() => {
                setPage(1);
                choose(t);
              }}
            >
              {t}
            </button>
          ))}
        </div>
        {!filtered ? (
          <section className="panel stack">
            {query.isError ? (
              <button onClick={() => query.refetch()}>
                Retry loading orders
              </button>
            ) : (
              <p>Loading orders…</p>
            )}
          </section>
        ) : filtered.length === 0 ? (
          <div className="panel stack">
            <Unavailable>
              {tab === "All" && page === 1
                ? "No orders placed yet. Review your cart and confirm at checkout to place an order."
                : "No orders in this section."}
            </Unavailable>
            {tab === "All" && page === 1 && (
              <Link className="action" to="/cart">
                View cart
              </Link>
            )}
          </div>
        ) : (
          filtered.map((o) => (
            <article key={o.id} className="panel stack">
              <div className="between">
                <h2>{o.restaurant}</h2>
                <b>{labels[o.status]}</b>
              </div>
              <p>
                {time(o.createdAt)} IST · ₹{o.total}
              </p>
              <p>
                {o.items.map((d) => d.quantity + " × " + d.name).join(", ")}
              </p>
              <div className="actions">
                <Link className="action" to={"/orders/" + o.id}>
                  Order details
                </Link>
                <OrderAction
                  secondary
                  action={reorder}
                  label="Reorder to cart"
                  id={o.id}
                />
              </div>
            </article>
          ))
        )}
        {(page > 1 || query.data?.has_more) && (
          <div className="actions">
            <button disabled={page === 1} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            Page {page}
            <button
              disabled={!query.data?.has_more}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </div>
        )}
      </div>
    </Page>
  );
}
export function OrderPage({ success }: { success?: boolean }) {
  const { id = "" } = useParams();
  const { session } = useSession();
  const reorder = useReorder();
  const cache = useQueryClient();
  const queryKey = ["order", session?.user.id, id];
  const query = useQuery({
    queryKey,
    enabled: !!session && !!id,
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) => getOrder(session!, id, !success, signal),
    refetchInterval: (q) =>
      success || ["CANCELLED", "DELIVERED"].includes(q.state.data?.status ?? "")
        ? false
        : 3000,
  });
  const order = query.data;
  async function cancel(orderId: string) {
    if (!session) return;
    await cache.cancelQueries({ queryKey });
    try {
      cache.setQueryData(queryKey, await cancelOrder(session, orderId));
    } finally {
      await cache.invalidateQueries({ queryKey });
      await cache.invalidateQueries({ queryKey: ["orders", session.user.id] });
    }
  }
  if (!order || order.id !== id)
    return (
      <Page
        title={query.isPending ? "Loading order…" : "Order unavailable"}
        back="/orders"
        label="Your orders"
      >
        {query.isError && (
          <button onClick={() => query.refetch()}>Retry loading order</button>
        )}
      </Page>
    );
  return (
    <Page
      title={success ? "Order placed" : "Order details"}
      back="/orders"
      label="Your orders"
    >
      <div className="split">
        <OrderSummary details={order} />
        <aside className="panel stack">
          <p>
            Order #{order.id} · {time(order.createdAt)} IST
          </p>
          {success ? (
            <>
              <CircleCheck size={46} className="text-green-700" />
              <Link className="action" to={"/orders/" + order.id}>
                Track order
              </Link>
              <Link className="textlink" to="/">
                Continue shopping
              </Link>
            </>
          ) : (
            <>
              {query.isError && (
                <p role="alert">Showing the last known status. Retrying…</p>
              )}
              <Tracking order={order} />
              {order.canCancel && (
                <OrderAction
                  action={cancel}
                  label="Cancel order"
                  id={order.id}
                  prompt="Cancel this order?"
                />
              )}
              <OrderAction
                secondary
                action={reorder}
                id={order.id}
                label="Reorder to cart"
              />
            </>
          )}
        </aside>
      </div>
    </Page>
  );
}
