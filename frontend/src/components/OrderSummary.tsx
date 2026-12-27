import type { Summary } from "../orders";
export function OrderSummary({ details }: { details: Summary }) {
  return (
    <section className="panel stack">
      <h2>{details.restaurant}</h2>
      {details.items.map((d) => (
        <div key={d.id}>
          <div className="between">
            <b>
              {d.quantity} × {d.name}
            </b>
            ₹{d.price} each
          </div>
          <small>
            {d.diet} · Allergens listed: {d.allergens.join(", ") || "None"}
          </small>
        </div>
      ))}
      <div className="between">
        Subtotal <span>₹{details.subtotal}</span>
      </div>
      <div className="between">
        <h3>Total</h3>
        <h3>₹{details.total}</h3>
      </div>
      <p>Delivery to {details.address}</p>
      <p>Estimated delivery · {details.eta} min</p>
    </section>
  );
}
