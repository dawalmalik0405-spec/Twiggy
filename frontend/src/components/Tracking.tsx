import { Circle, CheckCircle2 } from "lucide-react";
import { stages, labels, time, type Order } from "../orders";
export function Tracking({ order }: { order: Order }) {
  const steps =
    order.status === "CANCELLED" ? order.history.map((h) => h.status) : stages;
  return (
    <section aria-live="polite">
      <h2>{labels[order.status]}</h2>
      <p>Simulated delivery · Times in IST</p>
      <ol className="timeline">
        {steps.map((step) => {
          const event = order.history.find((e) => e.status === step);
          return (
            <li key={step} className={event ? "done" : ""}>
              {event ? <CheckCircle2 size={20} /> : <Circle size={20} />}
              <div>
                {labels[step]}
                {event && <p>{time(event.at)}</p>}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
