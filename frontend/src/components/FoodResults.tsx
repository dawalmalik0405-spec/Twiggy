import type { DishSummary } from "../api/restaurants";
import type { Browse } from "../hooks/useBrowse";
import { DishCard } from "./DishCard";

export function FoodResults({ dishes }: { dishes: DishSummary[] }) {
  return (
    <div className="menu">
      {dishes.map((dish) => (
        <DishCard
          key={dish.id}
          dish={dish}
          restaurant={dish.restaurant}
          open={dish.restaurant.is_open}
        />
      ))}
    </div>
  );
}

export function Pages({
  page,
  size,
  total,
  browse,
}: {
  page: number;
  size: number;
  total: number;
  browse: Browse;
}) {
  const count = Math.ceil(total / size);
  if (count <= 1 && page === 1) return null;
  function go(next: number) {
    browse.change({ page: String(next) });
    document.getElementById("results")?.scrollIntoView();
  }
  return (
    <div className="flex justify-center items-center gap-3 my-6">
      <button
        className="pill"
        disabled={page <= 1}
        onClick={() => go(Math.min(page - 1, Math.max(count, 1)))}
      >
        Previous
      </button>
      <span>
        Page {page} of {count || 1}
      </span>
      <button
        className="pill"
        disabled={page >= count}
        onClick={() => go(page + 1)}
      >
        Next
      </button>
    </div>
  );
}

export function CatalogueStatus({
  query,
}: {
  query: { error: Error | null; refetch: () => unknown };
}) {
  if (!query.error)
    return (
      <p className="py-10" role="status">
        Loading food…
      </p>
    );
  return (
    <div role="alert" className="py-10">
      <p>
        {query.error.name === "Error"
          ? query.error.message
          : "Could not load the catalogue."}
      </p>
      <button className="pill" onClick={() => query.refetch()}>
        Try again
      </button>
    </div>
  );
}
