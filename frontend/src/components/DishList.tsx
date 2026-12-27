import { DishCard } from "./DishCard";
import type { CartActions } from "./QuantityControl";
import type { Browse } from "../hooks/useBrowse";
import { filterMenu } from "../catalogue";
import { matchesDish } from "../search";
export type Favourites = { ids: string[]; toggle: (id: string) => void };
export function DishList({
  browse,
  cart,
  favourites,
}: {
  browse: Browse;
  cart?: CartActions;
  favourites?: Favourites;
}) {
  const {
    local,
    dishes,
    selected,
    params,
    veg,
    cheap,
    q,
    favs,
    open,
    cuisine,
  } = browse;
  const rows = local
    .filter(
      (r) =>
        (!selected || selected === r) &&
        (selected || !open || r.is_open) &&
        (selected || !cuisine || r.cuisine === cuisine),
    )
    .flatMap((r) =>
      filterMenu(r, dishes, q, veg, cheap)
        .filter(
          (d) =>
            matchesDish(d, params) &&
            (selected || !favs || favourites?.ids.includes(d.id)),
        )
        .map((d) => ({ d, r })),
    );
  if (!rows.length) return null;
  return (
    <section className="my-6">
      {!selected && <h2>{favs ? "Saved dishes" : "Matching dishes"}</h2>}
      <div className="menu">
        {rows.map(({ d, r }) => (
          <DishCard
            key={d.id}
            dish={d}
            restaurant={r}
            cart={cart}
            open={r.is_open}
            liked={favourites?.ids.includes(d.id)}
            onSave={favourites ? () => favourites.toggle(d.id) : undefined}
          />
        ))}
      </div>
    </section>
  );
}
