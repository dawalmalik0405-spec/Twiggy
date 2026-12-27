import { ArrowUpDown, ChevronDown } from "lucide-react";
import type { Browse } from "../hooks/useBrowse";
import { MoreFilters, filterKeys } from "./MoreFilters";
export function ResultFilters({ browse }: { browse: Browse }) {
  const {
    selected,
    favs,
    q,
    city,
    sort,
    change,
    params,
    veg,
    cheap,
    open,
    cuisine,
  } = browse;
  return (
    <>
      <div className="heading">
        <h2>
          {selected
            ? "Menu"
            : favs
              ? "Your favourites"
              : params.has("dishes")
                ? "Dishes in " + city
                : q
                  ? "Search results"
                  : city
                    ? "Restaurants in " + city
                    : "Restaurants"}
        </h2>
        {!selected && (
          <label className="sort">
            <ArrowUpDown size={16} />
            {sort}
            <ChevronDown size={14} />
            <select
              aria-label="Sort"
              value={sort}
              onChange={(e) => change({ sort: e.target.value })}
            >
              <option>Recommended</option>
              <option>Rating</option>
              <option>Price</option>
              <option>Highest price</option>
              <option>Delivery time</option>
              <option>Distance</option>
            </select>
          </label>
        )}
      </div>
      <div className="filters">
        {[
          ["veg", "Veg only"],
          ["cheap", "₹300 or less"],
          ...(selected ? [] : [["open", "Open now"]]),
        ].map(([key, label]) => (
          <button
            className="pill"
            key={key}
            aria-pressed={params.has(key)}
            onClick={() => change({ [key]: params.has(key) ? null : "1" })}
          >
            {label}
          </button>
        ))}
        {(q ||
          veg ||
          cheap ||
          open ||
          cuisine ||
          filterKeys.some((k) => params.has(k))) && (
          <button
            className="current"
            onClick={() => {
              change({
                veg: null,
                cheap: null,
                open: null,
                q: null,
                cuisine: null,
                ...Object.fromEntries(filterKeys.map((k) => [k, null])),
              });
            }}
          >
            Clear filters
          </button>
        )}
      </div>
      <MoreFilters browse={browse} />
    </>
  );
}
