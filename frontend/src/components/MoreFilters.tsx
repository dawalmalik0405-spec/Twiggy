import { allergens } from "../account";
import type { Browse } from "../hooks/useBrowse";
export const filterKeys = [
  "diet",
  "price",
  "rating",
  "eta",
  "spice",
  "band",
  "exclude",
];
export function MoreFilters({ browse }: { browse: Browse }) {
  const { params, change, selected } = browse;
  const excluded = params.get("exclude")?.split(",") ?? [];
  return (
    <details className="advanced">
      <summary>More filters</summary>
      <div className="pair">
        <label>
          Diet
          <select
            value={params.get("diet") ?? ""}
            onChange={(e) => change({ diet: e.target.value })}
          >
            <option value="">Any diet</option>
            <option value="veg">Vegetarian</option>
            <option value="egg">Egg</option>
            <option value="nonveg">Non-vegetarian</option>
            <option value="jain">Jain friendly</option>
          </select>
        </label>
        <label>
          Spice level
          <select
            value={params.get("spice") ?? ""}
            onChange={(e) => change({ spice: e.target.value })}
          >
            <option value="">Any level</option>
            {[0, 1, 2, 3, 4, 5].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        {[
          ["price", "Max price (₹)"],
          ["rating", "Minimum rating"],
          ["eta", "Max ETA (minutes)"],
        ].map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              type="number"
              min={0}
              max={key === "rating" ? 5 : undefined}
              step={key === "rating" ? 0.1 : 1}
              value={params.get(key) ?? ""}
              onChange={(e) => change({ [key]: e.target.value }, true)}
            />
          </label>
        ))}
        {!selected && (
          <label>
            Price band
            <select
              value={params.get("band") ?? ""}
              onChange={(e) => change({ band: e.target.value })}
            >
              <option value="">Any price band</option>
              {[1, 2, 3, 4].map((n) => (
                <option key={n} value={n}>
                  {"₹".repeat(n)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <fieldset>
        <legend>Exclude listed allergens</legend>
        <div className="choices">
          {Object.entries(allergens).map(([key, label]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={excluded.includes(key)}
                onChange={(e) =>
                  change({
                    exclude: (e.target.checked
                      ? [...excluded, key]
                      : excluded.filter((k) => k !== key)
                    ).join(","),
                  })
                }
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
    </details>
  );
}
