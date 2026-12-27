import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Check,
  ChevronRight,
  Plus,
  RotateCcw,
  Sparkles,
  Truck,
} from "lucide-react";
import { stream, type Tracking, type Turn } from "../api/genie";
import { useSession } from "../hooks/Session";
import { DishPhoto } from "./DishPhoto";

type Actions = { send: (text: string) => void; busy: boolean };
const labels: Record<string, string> = {
  search_restaurants: "Search restaurants",
  get_menu: "Read menu",
  view_cart: "Check cart",
  add_to_cart: "Update cart",
  preview_order: "Prepare preview",
  place_order: "Submit confirmation",
  track_order: "Check order status",
  cancel_order: "Cancel order",
};

function OrderCard({
  order,
  send,
  busy,
  live,
}: Actions & { order: Tracking; live: boolean }) {
  const session = useSession().session!;
  const [current, setCurrent] = useState(order);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    if (!live || ["CANCELLED", "DELIVERED"].includes(order.status)) return;
    const controller = new AbortController();
    void stream(
      session,
      controller.signal,
      (event) => {
        if (event.type === "order") {
          setCurrent(event.order);
          setOffline(false);
        }
      },
      order.id,
    ).catch(() => {
      if (!controller.signal.aborted) setOffline(true);
    });
    return () => controller.abort();
  }, [live, order.id, order.status, session]);
  return (
    <div className="gn-order">
      <b>
        <Truck size={18} />
        {current.status.replaceAll("_", " ")}
      </b>
      <p>
        {current.restaurant} · ₹{current.total}
      </p>
      {offline && (
        <p>Live updates paused. Open the order for its latest status.</p>
      )}
      <Link to={"/orders/" + current.id}>
        View order <ChevronRight size={15} />
      </Link>
      {live && current.can_cancel && (
        <button disabled={busy} onClick={() => send("cancel " + order.id)}>
          Request cancellation
        </button>
      )}
    </div>
  );
}

export function GenieMessages({
  turns,
  send,
  busy,
  retry,
}: Actions & { turns: Turn[]; retry: (text: string) => void }) {
  const latestOrder = turns.map((t) => !!t.order).lastIndexOf(true);
  return turns.map((turn, i) => {
    const last = i === turns.length - 1;
    return (
      <article className="gn-turn" key={turn.id}>
        <div className="gn-user">{turn.user}</div>
        <div className="gn-author">
          <Sparkles size={17} />
          Genie
        </div>
        {turn.tools.length > 0 && (
          <details className="gn-trace">
            <summary>
              <Activity size={14} />{" "}
              {turn.running
                ? labels[turn.running] || turn.running
                : turn.tools.length +
                  " tool " +
                  (turn.tools.length === 1 ? "call" : "calls")}
              <ChevronRight size={14} />
            </summary>
            {turn.tools.map((tool, j) => (
              <div key={j}>
                {labels[tool] || tool} <code>{tool}</code>
              </div>
            ))}
          </details>
        )}
        <div className={turn.approval ? "gn-preview" : "gn-answer"}>
          <div className="gn-text">{turn.reply}</div>
          {last && busy && !turn.reply && (
            <div className="gn-thinking" role="status">
              Working on it…
            </div>
          )}
          {turn.dishes?.map((d) => (
            <div className="gn-choice" key={d.id}>
              <DishPhoto name={d.name} />
              <div>
                <b>
                  {d.name} · ₹{d.price}
                </b>
                <Link
                  to={
                    "/?city=" +
                    encodeURIComponent(d.city) +
                    "&menu=" +
                    d.restaurant_id
                  }
                >
                  {d.restaurant} <ChevronRight size={12} />
                </Link>
                <small>
                  {d.diet} · {d.eta} min
                </small>
              </div>
              <button
                disabled={busy}
                aria-label={"Add " + d.name}
                onClick={() => send("Add " + d.id)}
              >
                <Plus size={15} />
                Add
              </button>
            </div>
          ))}
          {turn.order && (
            <OrderCard
              order={turn.order}
              send={send}
              busy={busy}
              live={i === latestOrder}
            />
          )}
          {last && turn.approval && !busy && (
            <div className="gn-approve">
              <button className="gn-primary" onClick={() => send("yes")}>
                <Check size={16} />
                {turn.approval === "place"
                  ? "Confirm order"
                  : turn.approval === "cancel"
                    ? "Confirm cancellation"
                    : "Yes, continue"}
              </button>
              <button onClick={() => send("no")}>No, stop</button>
            </div>
          )}
          {last && turn.failed && !busy && (
            <button onClick={() => retry(turn.user)}>
              <RotateCcw size={14} />
              Edit and retry
            </button>
          )}
        </div>
      </article>
    );
  });
}
